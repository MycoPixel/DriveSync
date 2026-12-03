"""Google OAuth2 for installed apps: loopback redirect flow + token refresh.

Uses the user's own OAuth desktop client (client_id / client_secret) from
config or the GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET environment variables.
Scopes requested: full drive access (read + write).
"""

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SCOPE = "https://www.googleapis.com/auth/drive"
SCOPE_READONLY = "https://www.googleapis.com/auth/drive.readonly"


def scope_for(config):
    """OAuth scope for this install: full access or read-only.

    Read-only accounts can still browse and download, but Google refuses
    every upload/delete/rename. The sync engine reports those failures as
    ordinary Drive errors; the pair form warns before a writable pair is
    created against a read-only scope.
    """
    if str(config.get("drive_scope") or "full").strip().lower() == "readonly":
        return SCOPE_READONLY
    return SCOPE


ACCOUNT_KWARGS = ("access_type=offline", "prompt=consent",
                  "include_granted_scopes=true")

# one refresh at a time: the worker and dashboard requests can hit an
# expired token together, and Google rotates refresh tokens
_REFRESH_LOCK = threading.Lock()


class AuthError(Exception):
    pass


class ReauthRequired(AuthError):
    """The stored sign-in can no longer be refreshed: the user must
    authorize again. Distinct from a network blip or a Drive outage, which
    fix themselves and must not send anyone back through the consent flow."""


class AuthCancelled(AuthError):
    """The user cancelled the interactive consent flow."""


REAUTH_HINT = (
    "Google no longer accepts this account's sign-in (it was revoked or "
    "has expired). Reconnect the account to continue syncing. If this "
    "keeps happening about every 7 days, your Google Cloud OAuth consent "
    "screen is probably still in 'Testing' - set it to 'In production' "
    "(see the README).")


class _CallbackServer(HTTPServer):
    """One-shot HTTP server that captures the ?code= query on the loopback."""

    def __init__(self, port):
        self.result = {}
        # interactive_auth() sets this to the per-attempt `state` so the
        # handler can reject callbacks that are not part of this flow
        self.expected_state = None
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _reply(self, status, body):
                data = ("<h2>DriveSync</h2><p>%s</p>" % body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                got = {k: v[0] for k, v in q.items()}
                if "code" not in got and "error" not in got:
                    # /favicon.ico, a port scan, a prefetch: not the
                    # callback, and must not wipe a real one
                    self._reply(404, "Nothing here.")
                    return
                if outer.expected_state is not None \
                        and got.get("state") != outer.expected_state:
                    self._reply(400, "This authorization response does not "
                                     "belong to the sign-in that is in "
                                     "progress, so it was ignored.")
                    return
                if outer.result:
                    # first valid callback wins; a replay changes nothing
                    self._reply(200, "Authorization was already received. "
                                     "You can close this tab.")
                    return
                outer.result = got
                if "error" in got:
                    self._reply(200, "Authorization was not completed. You "
                                     "can close this tab and try again in "
                                     "DriveSync.")
                else:
                    self._reply(200, "Authorization received. You can close "
                                     "this tab and return to the app.")

            def log_message(self, *args):
                pass

        super().__init__(("127.0.0.1", port), Handler)


def _client_credentials(config):
    cid = config.get("client_id") or __import__("os").environ.get("GOOGLE_CLIENT_ID", "")
    csec = config.get("client_secret") or __import__("os").environ.get("GOOGLE_CLIENT_SECRET", "")
    if not cid or not csec:
        raise AuthError(
            "No OAuth client configured. Create a Google Cloud 'Desktop app' "
            "client and set client_id / client_secret (see README).")
    return cid, csec


def interactive_auth(config, cancel_event=None):
    """Run the installed-app flow; returns the full token dict.

    Opens the browser when possible; always prints the URL so it can be
    pasted into a browser on a headless machine. ``cancel_event`` (a
    threading.Event) lets the dashboard's Cancel button abort the wait and
    release the loopback callback port.
    """
    client_id, client_secret = _client_credentials(config)
    port = int(config.get("auth_port", 53137))
    state = secrets.token_urlsafe(16)
    try:
        server = _CallbackServer(port)
    except OSError:
        # the configured port is taken (a second auth in flight, or an
        # unrelated service). The redirect URI travels in the request, so
        # any free loopback port works.
        server = _CallbackServer(0)
        port = server.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}"

    # PKCE protects the authorization code if it is intercepted between
    # the browser and the loopback callback.
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = base64.urlsafe_b64encode(
        hashlib.sha256(code_verifier.encode("ascii")).digest()
    ).rstrip(b"=").decode("ascii")

    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": scope_for(config),
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    params.update(dict(kv.split("=") for kv in ACCOUNT_KWARGS))
    url = AUTH_URL + "?" + urllib.parse.urlencode(params)

    server.expected_state = state
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    print("\nOpening your browser to authorize DriveSync...")
    print("If it does not open, visit this URL manually:\n")
    print(url + "\n")
    try:
        webbrowser.open(url)
    except Exception:
        pass

    try:
        deadline = time.time() + 300  # 5 minutes to complete consent
        while time.time() < deadline and "code" not in server.result \
                and "error" not in server.result:
            if cancel_event is not None and cancel_event.is_set():
                raise AuthCancelled("Sign-in cancelled.")
            time.sleep(0.3)
    finally:
        server.shutdown()
        server.server_close()
    result = server.result
    if "code" not in result and "error" not in result:
        raise AuthError("Timed out waiting for Google authorization "
                        "(5 minutes). Start the sign-in again when you are "
                        "ready.")
    if "error" in result:
        raise AuthError(f"Authorization failed: {result['error']}")
    # the handler already filters on state; this is defence in depth
    if result.get("state") != state:
        raise AuthError("OAuth state mismatch (possible forged callback).")

    tokens = exchange_code(client_id, client_secret, result["code"],
                           redirect_uri, code_verifier=code_verifier)
    tokens.update({"client_id": client_id, "client_secret": client_secret})
    return tokens


def _with_expiry(tokens):
    """Stamp expires_at on a token response (Google only sends expires_in)."""
    if not tokens.get("access_token"):
        raise AuthError("Token response contained no access token; "
                        "re-run authorization.")
    try:
        expires_in = int(tokens.get("expires_in", 3600))
    except (TypeError, ValueError):
        expires_in = 3600
    tokens["expires_in"] = expires_in
    tokens["expires_at"] = time.time() + expires_in
    return tokens


def exchange_code(client_id, client_secret, code, redirect_uri,
                  code_verifier=None):
    data = {
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }
    if code_verifier:
        data["code_verifier"] = code_verifier
    resp = requests.post(TOKEN_URL, data=data, timeout=30)
    if resp.status_code != 200:
        raise AuthError(f"Token exchange failed: {resp.text[:300]}")
    return _with_expiry(resp.json())


def refresh_tokens(client_id, client_secret, refresh_token):
    resp = requests.post(TOKEN_URL, data={
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }, timeout=30)
    if resp.status_code != 200:
        if _is_invalid_grant(resp):
            raise ReauthRequired(REAUTH_HINT)
        raise AuthError(f"Token refresh failed: {resp.text[:300]}")
    return _with_expiry(resp.json())


def _is_invalid_grant(resp):
    """True for Google's 'refresh token is dead' answer (revoked, expired,
    password changed, or Testing-mode 7-day expiry)."""
    try:
        body = resp.json()
    except ValueError:
        return False
    return isinstance(body, dict) and body.get("error") == "invalid_grant"


def token_snapshot(token_json):
    """The fields a refresh can change (used to avoid needless DB writes)."""
    return (token_json.get("access_token"), token_json.get("expires_at"),
            token_json.get("refresh_token"))


def access_token_persisting(store, account_id, token_json):
    """access_token() for store-backed accounts, saving real refreshes.

    Drive calls this provider on every request; writing the row each time
    would turn a read-only listing into a burst of database writes.
    """
    before = token_snapshot(token_json)
    tok = access_token(token_json)
    if token_snapshot(token_json) != before:
        store.update_account_tokens(account_id, token_json)
    return tok


def access_token(token_json):
    """Return a valid access token, refreshing when expired.

    Mutates token_json in place; callers that own a store should persist it
    (store.update_account_tokens) so a rotated refresh token survives.
    """
    if not token_json.get("refresh_token"):
        raise ReauthRequired("No refresh token is stored for this account; "
                             "reconnect it.")
    expires_at = token_json.get("expires_at", 0)
    if time.time() < expires_at - 60 and token_json.get("access_token"):
        return token_json["access_token"]

    with _REFRESH_LOCK:
        # another thread may have refreshed while this one waited: re-check
        # before spending a call (and possibly rotating the token again)
        expires_at = token_json.get("expires_at", 0)
        if time.time() < expires_at - 60 and token_json.get("access_token"):
            return token_json["access_token"]
        client_id = token_json.get("client_id")
        client_secret = token_json.get("client_secret")
        if not (client_id and client_secret):
            raise ReauthRequired("This account has no OAuth client "
                                 "credentials stored; reconnect it.")
        fresh = _with_expiry(refresh_tokens(client_id, client_secret,
                                            token_json["refresh_token"]))
        token_json["access_token"] = fresh["access_token"]
        token_json["expires_in"] = fresh["expires_in"]
        token_json["expires_at"] = fresh["expires_at"]
        if fresh.get("refresh_token"):
            token_json["refresh_token"] = fresh["refresh_token"]
        return token_json["access_token"]


def whoami(access_token_value):
    """Fetch the signed-in user's email via the Drive about endpoint."""
    resp = requests.get(
        "https://www.googleapis.com/drive/v3/about",
        params={"fields": "user"},
        headers={"Authorization": f"Bearer {access_token_value}"},
        timeout=30)
    if resp.status_code != 200:
        raise AuthError(f"Could not read account info: {resp.text[:300]}")
    return resp.json().get("user", {})


def revoke_token(token_json):
    """Best-effort revocation of a stored Google grant.

    Google keeps honoring a refresh token until it is revoked, even after
    the local account row is deleted. This is deliberately best-effort:
    removing the local account must succeed even when offline, so the
    caller reports the outcome instead of failing the deletion.
    """
    token = (token_json or {}).get("refresh_token") \
        or (token_json or {}).get("access_token")
    if not token:
        return False, "no token stored"
    try:
        resp = requests.post(REVOKE_URL, data={"token": token}, timeout=10)
    except requests.RequestException as exc:
        return False, f"could not reach Google ({exc.__class__.__name__})"
    if resp.status_code in (200, 204):
        return True, "revoked"
    return False, f"Google answered HTTP {resp.status_code}"


def validate_client(client_id, client_secret):
    """Check an OAuth client without starting the consent flow.

    A deliberate token exchange with a bogus code distinguishes a bad
    client (``invalid_client`` / ``unauthorized_client``) from a good one
    (Google answers ``invalid_grant`` because the code is fake). Returns
    ``(ok, message)`` and never raises.
    """
    client_id = str(client_id or "").strip()
    client_secret = str(client_secret or "").strip()
    if not client_id or not client_secret:
        return False, "Client ID and client secret are both required."
    if not client_id.endswith(".apps.googleusercontent.com") \
            or "." not in client_id:
        return False, ("That does not look like a Google OAuth client ID "
                       "(it should end with .apps.googleusercontent.com).")
    try:
        resp = requests.post(TOKEN_URL, data={
            "client_id": client_id,
            "client_secret": client_secret,
            "code": "drivesync-connection-test",
            "grant_type": "authorization_code",
            "redirect_uri": "http://127.0.0.1",
        }, timeout=15)
    except requests.RequestException as exc:
        return False, ("Could not reach Google to test the credentials "
                       f"({exc.__class__.__name__}). Check your connection.")
    try:
        body = resp.json()
    except ValueError:
        body = {}
    error = str(body.get("error") or "")
    if error in ("invalid_client", "unauthorized_client"):
        return False, ("Google rejected this client ID/secret. Copy them "
                       "again from the OAuth client page (Desktop app type).")
    if resp.status_code >= 500:
        return False, "Google is having trouble right now; try again shortly."
    # invalid_grant is expected for the fake code: the client itself is valid
    return True, ("Credentials look valid. You can connect the account now.")


def token_from_json(raw):
    return json.loads(raw) if isinstance(raw, str) else raw


def restore_client_credentials(store, cfg=None):
    """Refill missing client_id/client_secret from an authorized account.

    Tokens saved by `interactive_auth` carry the OAuth client that created
    them, so losing config.json (an old installer, a hand-cleaned data dir)
    no longer forces the user to paste the values again. Returns the
    (possibly rewritten) config; never raises.
    """
    from .config import load_config, update_config

    current = dict(cfg or load_config())
    if current.get("client_id") and current.get("client_secret"):
        return current
    try:
        accounts = store.accounts() if store is not None else []
    except Exception:
        accounts = []
    for account in accounts:
        try:
            raw = account["token_json"]
            token = token_from_json(raw)
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        if not isinstance(token, dict):
            continue
        client_id = str(token.get("client_id") or "").strip()
        client_secret = str(token.get("client_secret") or "").strip()
        if not (client_id and client_secret):
            continue
        try:
            restored = update_config(client_id=client_id,
                                     client_secret=client_secret)
        except (ValueError, OSError):
            return current
        try:
            store.log(None, "client-restored", "",
                      "OAuth client restored from the authorized account")
        except Exception:
            pass
        return restored
    return current
