"""Look and feel for the GTK app and the web dashboard.

One source of truth: the palettes below feed both the GTK CSS builder and
the dashboard's generated ``theme.css``.  Base themes and decorative styles
are separate choices, and every decorative style ships in both light and
dark where that makes sense:

  base themes
  -----------
  light          the original Material 3 palette
  dark           a proper dark palette (native widgets follow via the
                 gtk-application-prefer-dark-theme flag)
  system         follows the desktop's light/dark preference (GNOME
                 color-scheme, falling back to GTK_THEME / desktop hints)

  style variants
  --------------
  glass-*        "liquid glass": translucent layered panels over a gradient
  aurora-*       liquid glass over a teal/violet aurora
  graphite-*     near-monochrome greys with hairline borders
  nord-*         the Nord community palette
  catppuccin-*   Catppuccin Latte and Mocha
  amoled         true-black OLED palette
  high-contrast  WCAG-friendly black/white/yellow
  paper          warm low-blue-light reading theme

The accent color tints every action button, the focused entry border, the
checked tab and the list-selection highlight.  It can be one of the presets,
``system`` (read the desktop's accent), or any ``#RRGGBB`` value, whose
shades are derived here.

The module imports GTK only inside apply() — building CSS stays pure so it
is testable headless.
"""

import os
import re
import sys

# Theme keys are grouped for the UI: base themes first, then the decorative
# styles.  A theme may be dark without a "-dark" suffix (amoled,
# high-contrast), so is_dark() is the authoritative check.
BASE_THEMES = ("system", "light", "dark")
STYLE_THEMES = (
    "glass-light", "glass-dark",
    "aurora-light", "aurora-dark",
    "graphite-light", "graphite-dark",
    "nord-light", "nord-dark",
    "catppuccin-latte", "catppuccin-mocha",
    "amoled", "high-contrast", "paper",
)
THEMES = BASE_THEMES + STYLE_THEMES

# Configs written before the light/dark split keep working. They map to the
# variant they used to be (both were dark-only).
LEGACY_THEMES = {"glass": "glass-dark", "graphite": "graphite-dark"}

# Resolved palettes that need the dark GTK flag.
DARK_THEMES = ("dark", "glass-dark", "aurora-dark", "graphite-dark",
               "nord-dark", "catppuccin-mocha", "amoled", "high-contrast")

THEME_GROUPS = (
    ("Base theme", BASE_THEMES),
    ("Style variants", STYLE_THEMES),
)

THEME_LABELS = {
    "system": "System",
    "light": "Light",
    "dark": "Dark",
    "glass-light": "Liquid glass light",
    "glass-dark": "Liquid glass dark",
    "aurora-light": "Aurora light",
    "aurora-dark": "Aurora dark",
    "graphite-light": "Graphite light",
    "graphite-dark": "Graphite dark",
    "nord-light": "Nord light",
    "nord-dark": "Nord dark",
    "catppuccin-latte": "Catppuccin Latte",
    "catppuccin-mocha": "Catppuccin Mocha",
    "amoled": "AMOLED",
    "high-contrast": "High contrast",
    "paper": "Paper",
}

ACCENTS = {
    # strong/pressed: action buttons; soft/ink: checked tab + selection in
    # light themes; rgba: translucent selection for glass themes
    "blue":   {"strong": "#0B57D0", "pressed": "#0842A0", "soft": "#C2E7FF",
               "ink": "#001D35", "rgba": "rgba(11,87,208,0.35)"},
    "teal":   {"strong": "#00796B", "pressed": "#005C50", "soft": "#B2DFDB",
               "ink": "#00201C", "rgba": "rgba(0,121,107,0.35)"},
    "green":  {"strong": "#188038", "pressed": "#106328", "soft": "#C8E6C9",
               "ink": "#0B2313", "rgba": "rgba(24,128,56,0.35)"},
    "purple": {"strong": "#7B1FA2", "pressed": "#5E1780", "soft": "#E1BEE7",
               "ink": "#2A0E35", "rgba": "rgba(123,31,162,0.35)"},
    "pink":   {"strong": "#C2185B", "pressed": "#95134A", "soft": "#F8BBD0",
               "ink": "#33091A", "rgba": "rgba(194,24,91,0.35)"},
    "orange": {"strong": "#E65100", "pressed": "#A83A00", "soft": "#FFE0B2",
               "ink": "#2B1300", "rgba": "rgba(230,81,0,0.35)"},
    "red":    {"strong": "#B3261E", "pressed": "#871A15", "soft": "#F9C7C4",
               "ink": "#2C0C0A", "rgba": "rgba(179,38,30,0.35)"},
}

# Dashboard accent shades.  The web UI needs a light and a dark rendering of
# each preset; keeping them here stops app.js from carrying its own copy.
ACCENTS_WEB = {
    "blue":   {"light": ("#0B57D0", "#0842A0"),
               "dark":  ("#6EA8FF", "#3B82F6")},
    "teal":   {"light": ("#00796B", "#005C50"),
               "dark":  ("#4DD0C0", "#26A69A")},
    "green":  {"light": ("#188038", "#106328"),
               "dark":  ("#66D19E", "#34A06A")},
    "purple": {"light": ("#7B1FA2", "#5E1780"),
               "dark":  ("#CE93D8", "#AB47BC")},
    "pink":   {"light": ("#C2185B", "#95134A"),
               "dark":  ("#F48FB1", "#EC407A")},
    "orange": {"light": ("#E65100", "#A83A00"),
               "dark":  ("#FFB74D", "#FB8C00")},
    "red":    {"light": ("#B3261E", "#871A15"),
               "dark":  ("#EF8A80", "#E05548")},
}

# GNOME 47+ accent-color names.  KDE is read from kdeglobals instead.
GNOME_ACCENTS = {
    "blue": "#3584E4", "teal": "#2190A4", "green": "#3A944A",
    "yellow": "#C88800", "orange": "#ED5B00", "red": "#E62D42",
    "pink": "#D56199", "purple": "#9141AC", "slate": "#6F8396",
}

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

# swatch chips for the Options tab (theme-independent)
_SWATCH_CSS = """
button.swatch { padding: 0; min-width: 30px; min-height: 26px;
  border-radius: 10px; border: 2px solid transparent; }
button.swatch-blue   { background-color: #0B57D0; }
button.swatch-teal   { background-color: #00796B; }
button.swatch-green  { background-color: #188038; }
button.swatch-purple { background-color: #7B1FA2; }
button.swatch-pink   { background-color: #C2185B; }
button.swatch-orange { background-color: #E65100; }
button.swatch-red    { background-color: #B3261E; }
button.swatch-system { background-image: linear-gradient(135deg,
  #0B57D0 0%, #0B57D0 25%, #00796B 25%, #00796B 50%,
  #C2185B 50%, #C2185B 75%, #E65100 75%, #E65100 100%); }
button.swatch.selected {
  border: 2px solid #FFFFFF;
  box-shadow: 0 0 0 2px rgba(0,0,0,0.45);
}
"""

# Every palette carries the GTK tokens (used by _CSS_TEMPLATE) plus the
# handful of dashboard tokens that cannot be derived (heading/danger/warn,
# the solid fallback, and the glass toast).  `glass` marks styles that get
# the specular sheen; `scheme` is emitted as color-scheme for the browser.
_PALETTES = {
    "light": {
        "win_bg": "background-color: #F8FAFD;",
        "headerbar_bg": "background-color: #E9EEF6;",
        "header_text": "#1F1F1F",
        "subtitle": "#444746",
        "card_bg": "#FFFFFF",
        "border": "#E1E8EF",
        "text": "#202124",
        "muted": "#444746",
        "dim": "#5E5E5E",
        "entry_bg": "#FFFFFF",
        "entry_border": "#C4C7C5",
        "btn_bg": "#E9EEF6",
        "btn_text": "${a_strong}",
        "btn_hover": "#DCE5F2",
        "btn_active": "#CFDAEA",
        "tab_hover": "#E9EEF6",
        "tree_hover": "#F0F4F9",
        "header_btn_bg": "#F0F4F9",
        "sel_backdrop_bg": "#D8E2EF",
        "sel_backdrop_ink": "#001D35",
        "sel_bg": "${a_soft}",
        "sel_ink": "${a_ink}",
        "tv_bg": "#FFFFFF",
        "card_radius": "16px",
        "ok": "#146C2E",
        "heading": "#002F86",
        "danger": "#B3261E",
        "danger_hover": "#991F18",
        "warn": "#8A5A12",
        "toast_bg": "#002F86",
        "web_bg": "#F5F7FB",
        "glass": False,
        "scheme": "light",
    },
    "dark": {
        "win_bg": "background-color: #131922;",
        "headerbar_bg": "background-color: #1A212B;",
        "header_text": "#F2F6FC",
        "subtitle": "#9AA6B5",
        "card_bg": "#1E2530",
        "border": "#2A323E",
        "text": "#E7ECF3",
        "muted": "#9AA6B5",
        "dim": "#8A94A3",
        "entry_bg": "#171D26",
        "entry_border": "#3A434F",
        "btn_bg": "#232B37",
        "btn_text": "#DCE6F2",
        "btn_hover": "#2C3542",
        "btn_active": "#343E4C",
        "tab_hover": "#232B37",
        "tree_hover": "#232B37",
        "header_btn_bg": "#232B37",
        "sel_backdrop_bg": "#242D3A",
        "sel_backdrop_ink": "#E7ECF3",
        "sel_bg": "${a_strong}",
        "sel_ink": "#FFFFFF",
        "tv_bg": "#1E2530",
        "card_radius": "16px",
        "ok": "#5FDD8C",
        "heading": "#9CC2FF",
        "danger": "#FF7B7B",
        "danger_hover": "#E05548",
        "warn": "#FFBF5E",
        "toast_bg": "#1B212D",
        "web_bg": "#12161F",
        "glass": False,
        "scheme": "dark",
    },
    "glass-light": {
        "win_bg": "background-image: linear-gradient(160deg, #EEF5FF 0%, "
                  "#DCE8F8 52%, #F7FAFF 100%);",
        "headerbar_bg": "background-color: rgba(255,255,255,0.55);",
        "header_text": "#10233F",
        "subtitle": "rgba(16,35,63,0.68)",
        "card_bg": "rgba(255,255,255,0.58)",
        "border": "rgba(16,35,63,0.14)",
        "text": "#10233F",
        "muted": "rgba(16,35,63,0.68)",
        "dim": "rgba(16,35,63,0.55)",
        "entry_bg": "rgba(255,255,255,0.68)",
        "entry_border": "rgba(16,35,63,0.22)",
        "btn_bg": "rgba(255,255,255,0.50)",
        "btn_text": "#10233F",
        "btn_hover": "rgba(255,255,255,0.72)",
        "btn_active": "rgba(255,255,255,0.88)",
        "tab_hover": "rgba(255,255,255,0.45)",
        "tree_hover": "rgba(16,35,63,0.06)",
        "header_btn_bg": "rgba(255,255,255,0.55)",
        "sel_backdrop_bg": "${a_soft}",
        "sel_backdrop_ink": "${a_ink}",
        "sel_bg": "${a_soft}",
        "sel_ink": "${a_ink}",
        "tv_bg": "rgba(255,255,255,0.35)",
        "card_radius": "20px",
        "ok": "#0F7A3D",
        "heading": "#173B6B",
        "danger": "#B3261E",
        "danger_hover": "#991F18",
        "warn": "#8A5A12",
        "toast_bg": "rgba(16,35,63,0.88)",
        "web_bg": "#E8F0FC",
        "glass": True,
        "scheme": "light",
    },
    "glass-dark": {
        "win_bg": "background-image: linear-gradient(160deg, #3A4A66 0%, "
                  "#1B2432 55%, #10141C 100%);",
        "headerbar_bg": "background-color: rgba(255,255,255,0.07);",
        "header_text": "#F4F8FF",
        "subtitle": "rgba(233,240,255,0.72)",
        "card_bg": "rgba(255,255,255,0.10)",
        "border": "rgba(255,255,255,0.16)",
        "text": "#F2F6FF",
        "muted": "rgba(233,240,255,0.75)",
        "dim": "rgba(233,240,255,0.60)",
        "entry_bg": "rgba(8,12,20,0.35)",
        "entry_border": "rgba(255,255,255,0.24)",
        "btn_bg": "rgba(255,255,255,0.10)",
        "btn_text": "#F2F6FF",
        "btn_hover": "rgba(255,255,255,0.17)",
        "btn_active": "rgba(255,255,255,0.24)",
        "tab_hover": "rgba(255,255,255,0.10)",
        "tree_hover": "rgba(255,255,255,0.08)",
        "header_btn_bg": "rgba(255,255,255,0.10)",
        "sel_backdrop_bg": "${a_rgba}",
        "sel_backdrop_ink": "#FFFFFF",
        "sel_bg": "${a_rgba}",
        "sel_ink": "#FFFFFF",
        "tv_bg": "rgba(255,255,255,0.03)",
        "card_radius": "20px",
        "ok": "#7CEBA8",
        "heading": "#DCE6FF",
        "danger": "#FF9C9C",
        "danger_hover": "#E05548",
        "warn": "#FFBF5E",
        "toast_bg": "rgba(16,20,28,0.85)",
        "web_bg": "#1B2432",
        "glass": True,
        "scheme": "dark",
    },
    "graphite-light": {
        "win_bg": "background-color: #F5F5F7;",
        "headerbar_bg": "background-color: #ECECEF;",
        "header_text": "#1D1D20",
        "subtitle": "#5F5F66",
        "card_bg": "#FFFFFF",
        "border": "#DCDCE1",
        "text": "#1D1D20",
        "muted": "#5F5F66",
        "dim": "#717178",
        "entry_bg": "#FFFFFF",
        "entry_border": "#C9C9CF",
        "btn_bg": "#ECECEF",
        "btn_text": "#26262A",
        "btn_hover": "#E2E2E6",
        "btn_active": "#D7D7DC",
        "tab_hover": "#ECECEF",
        "tree_hover": "#F0F0F3",
        "header_btn_bg": "#F0F0F3",
        "sel_backdrop_bg": "#E4E4E8",
        "sel_backdrop_ink": "#1D1D20",
        "sel_bg": "${a_soft}",
        "sel_ink": "${a_ink}",
        "tv_bg": "#FFFFFF",
        "card_radius": "12px",
        "ok": "#146C2E",
        "heading": "#26262A",
        "danger": "#B3261E",
        "danger_hover": "#991F18",
        "warn": "#8A5A12",
        "toast_bg": "#26262A",
        "web_bg": "#F5F5F7",
        "glass": False,
        "scheme": "light",
    },
    "graphite-dark": {
        "win_bg": "background-color: #1B1B1D;",
        "headerbar_bg": "background-color: #242427;",
        "header_text": "#ECECEF",
        "subtitle": "#A2A2A9",
        "card_bg": "#26262A",
        "border": "#343438",
        "text": "#E6E6EA",
        "muted": "#A2A2A9",
        "dim": "#8F8F96",
        "entry_bg": "#202023",
        "entry_border": "#3D3D42",
        "btn_bg": "#303034",
        "btn_text": "#DADADF",
        "btn_hover": "#3A3A3F",
        "btn_active": "#44444A",
        "tab_hover": "#303034",
        "tree_hover": "#303034",
        "header_btn_bg": "#303034",
        "sel_backdrop_bg": "#2C2C31",
        "sel_backdrop_ink": "#E6E6EA",
        "sel_bg": "${a_strong}",
        "sel_ink": "#FFFFFF",
        "tv_bg": "#26262A",
        "card_radius": "12px",
        "ok": "#6FCF8E",
        "heading": "#C9C9CF",
        "danger": "#FF7B7B",
        "danger_hover": "#E05548",
        "warn": "#FFBF5E",
        "toast_bg": "#1B1B1D",
        "web_bg": "#1B1B1D",
        "glass": False,
        "scheme": "dark",
    },
    "aurora-light": {
        "win_bg": "background-image: linear-gradient(160deg, #EEF7FF 0%, "
                  "#E6F7F3 50%, #F7F0FF 100%);",
        "headerbar_bg": "background-color: rgba(255,255,255,0.55);",
        "header_text": "#10233F",
        "subtitle": "rgba(16,35,63,0.68)",
        "card_bg": "rgba(255,255,255,0.56)",
        "border": "rgba(16,35,63,0.14)",
        "text": "#10233F",
        "muted": "rgba(16,35,63,0.68)",
        "dim": "rgba(16,35,63,0.55)",
        "entry_bg": "rgba(255,255,255,0.68)",
        "entry_border": "rgba(16,35,63,0.22)",
        "btn_bg": "rgba(255,255,255,0.50)",
        "btn_text": "#10233F",
        "btn_hover": "rgba(255,255,255,0.72)",
        "btn_active": "rgba(255,255,255,0.88)",
        "tab_hover": "rgba(255,255,255,0.45)",
        "tree_hover": "rgba(16,35,63,0.06)",
        "header_btn_bg": "rgba(255,255,255,0.55)",
        "sel_backdrop_bg": "${a_soft}",
        "sel_backdrop_ink": "${a_ink}",
        "sel_bg": "${a_soft}",
        "sel_ink": "${a_ink}",
        "tv_bg": "rgba(255,255,255,0.35)",
        "card_radius": "22px",
        "ok": "#0F7A3D",
        "heading": "#173B6B",
        "danger": "#B3261E",
        "danger_hover": "#991F18",
        "warn": "#8A5A12",
        "toast_bg": "rgba(16,35,63,0.88)",
        "web_bg": "#E8F0FC",
        "glass": True,
        "scheme": "light",
    },
    "aurora-dark": {
        "win_bg": "background-image: linear-gradient(160deg, #33456B 0%, "
                  "#1B2436 55%, #0D1018 100%);",
        "headerbar_bg": "background-color: rgba(255,255,255,0.07);",
        "header_text": "#F4F8FF",
        "subtitle": "rgba(233,240,255,0.72)",
        "card_bg": "rgba(255,255,255,0.09)",
        "border": "rgba(255,255,255,0.16)",
        "text": "#F2F6FF",
        "muted": "rgba(233,240,255,0.75)",
        "dim": "rgba(233,240,255,0.60)",
        "entry_bg": "rgba(8,12,20,0.35)",
        "entry_border": "rgba(255,255,255,0.24)",
        "btn_bg": "rgba(255,255,255,0.10)",
        "btn_text": "#F2F6FF",
        "btn_hover": "rgba(255,255,255,0.17)",
        "btn_active": "rgba(255,255,255,0.24)",
        "tab_hover": "rgba(255,255,255,0.10)",
        "tree_hover": "rgba(255,255,255,0.08)",
        "header_btn_bg": "rgba(255,255,255,0.10)",
        "sel_backdrop_bg": "${a_rgba}",
        "sel_backdrop_ink": "#FFFFFF",
        "sel_bg": "${a_rgba}",
        "sel_ink": "#FFFFFF",
        "tv_bg": "rgba(255,255,255,0.03)",
        "card_radius": "22px",
        "ok": "#7CEBA8",
        "heading": "#DCE6FF",
        "danger": "#FF9C9C",
        "danger_hover": "#E05548",
        "warn": "#FFBF5E",
        "toast_bg": "rgba(16,20,28,0.85)",
        "web_bg": "#1B2432",
        "glass": True,
        "scheme": "dark",
    },
    "nord-light": {
        "win_bg": "background-color: #ECEFF4;",
        "headerbar_bg": "background-color: #E5E9F0;",
        "header_text": "#2E3440",
        "subtitle": "#4C566A",
        "card_bg": "#FFFFFF",
        "border": "#D8DEE9",
        "text": "#2E3440",
        "muted": "#4C566A",
        "dim": "#616E88",
        "entry_bg": "#FFFFFF",
        "entry_border": "#C2C9D6",
        "btn_bg": "#E5E9F0",
        "btn_text": "#3B4252",
        "btn_hover": "#DBE1EA",
        "btn_active": "#CFD6E2",
        "tab_hover": "#E5E9F0",
        "tree_hover": "#F0F2F6",
        "header_btn_bg": "#EEF1F5",
        "sel_backdrop_bg": "#D8DEE9",
        "sel_backdrop_ink": "#2E3440",
        "sel_bg": "${a_soft}",
        "sel_ink": "${a_ink}",
        "tv_bg": "#FFFFFF",
        "card_radius": "14px",
        "ok": "#2F7D4F",
        "heading": "#3B4252",
        "danger": "#BF616A",
        "danger_hover": "#A54B55",
        "warn": "#8A5A12",
        "toast_bg": "#2E3440",
        "web_bg": "#ECEFF4",
        "glass": False,
        "scheme": "light",
    },
    "nord-dark": {
        "win_bg": "background-color: #2E3440;",
        "headerbar_bg": "background-color: #3B4252;",
        "header_text": "#ECEFF4",
        "subtitle": "#A3ABBC",
        "card_bg": "#353C4A",
        "border": "#434C5E",
        "text": "#ECEFF4",
        "muted": "#A3ABBC",
        "dim": "#8F98AA",
        "entry_bg": "#2B303B",
        "entry_border": "#4C566A",
        "btn_bg": "#3B4252",
        "btn_text": "#E5E9F0",
        "btn_hover": "#434C5E",
        "btn_active": "#4C566A",
        "tab_hover": "#3B4252",
        "tree_hover": "#3B4252",
        "header_btn_bg": "#3B4252",
        "sel_backdrop_bg": "#434C5E",
        "sel_backdrop_ink": "#ECEFF4",
        "sel_bg": "${a_strong}",
        "sel_ink": "#FFFFFF",
        "tv_bg": "#353C4A",
        "card_radius": "14px",
        "ok": "#A3BE8C",
        "heading": "#D8DEE9",
        "danger": "#BF616A",
        "danger_hover": "#A54B55",
        "warn": "#EBCB8B",
        "toast_bg": "#20252E",
        "web_bg": "#2E3440",
        "glass": False,
        "scheme": "dark",
    },
    "catppuccin-latte": {
        "win_bg": "background-color: #EFF1F5;",
        "headerbar_bg": "background-color: #E6E9EF;",
        "header_text": "#4C4F69",
        "subtitle": "#6C6F85",
        "card_bg": "#FFFFFF",
        "border": "#DCE0E8",
        "text": "#4C4F69",
        "muted": "#6C6F85",
        "dim": "#8C8FA1",
        "entry_bg": "#FFFFFF",
        "entry_border": "#CCD0DA",
        "btn_bg": "#E6E9EF",
        "btn_text": "#4C4F69",
        "btn_hover": "#DCE0E8",
        "btn_active": "#CCD0DA",
        "tab_hover": "#E6E9EF",
        "tree_hover": "#F2F4F8",
        "header_btn_bg": "#EEF0F4",
        "sel_backdrop_bg": "#DCE0E8",
        "sel_backdrop_ink": "#4C4F69",
        "sel_bg": "${a_soft}",
        "sel_ink": "${a_ink}",
        "tv_bg": "#FFFFFF",
        "card_radius": "16px",
        "ok": "#40A02B",
        "heading": "#1E1E2E",
        "danger": "#D20F39",
        "danger_hover": "#B00C30",
        "warn": "#DF8E1D",
        "toast_bg": "#4C4F69",
        "web_bg": "#EFF1F5",
        "glass": False,
        "scheme": "light",
    },
    "catppuccin-mocha": {
        "win_bg": "background-color: #1E1E2E;",
        "headerbar_bg": "background-color: #181825;",
        "header_text": "#CDD6F4",
        "subtitle": "#A6ADC8",
        "card_bg": "#252537",
        "border": "#313244",
        "text": "#CDD6F4",
        "muted": "#A6ADC8",
        "dim": "#9399B2",
        "entry_bg": "#181825",
        "entry_border": "#45475A",
        "btn_bg": "#313244",
        "btn_text": "#CDD6F4",
        "btn_hover": "#3B3B52",
        "btn_active": "#45475A",
        "tab_hover": "#313244",
        "tree_hover": "#313244",
        "header_btn_bg": "#313244",
        "sel_backdrop_bg": "#45475A",
        "sel_backdrop_ink": "#CDD6F4",
        "sel_bg": "${a_strong}",
        "sel_ink": "#11111B",
        "tv_bg": "#252537",
        "card_radius": "16px",
        "ok": "#A6E3A1",
        "heading": "#CDD6F4",
        "danger": "#F38BA8",
        "danger_hover": "#E06C8A",
        "warn": "#F9E2AF",
        "toast_bg": "#11111B",
        "web_bg": "#1E1E2E",
        "glass": False,
        "scheme": "dark",
    },
    "amoled": {
        "win_bg": "background-color: #000000;",
        "headerbar_bg": "background-color: #0A0A0A;",
        "header_text": "#F5F5F5",
        "subtitle": "#A8A8A8",
        "card_bg": "#0D0D0D",
        "border": "#222222",
        "text": "#F5F5F5",
        "muted": "#A8A8A8",
        "dim": "#8A8A8A",
        "entry_bg": "#050505",
        "entry_border": "#333333",
        "btn_bg": "#141414",
        "btn_text": "#F5F5F5",
        "btn_hover": "#1E1E1E",
        "btn_active": "#282828",
        "tab_hover": "#141414",
        "tree_hover": "#141414",
        "header_btn_bg": "#141414",
        "sel_backdrop_bg": "#222222",
        "sel_backdrop_ink": "#FFFFFF",
        "sel_bg": "${a_strong}",
        "sel_ink": "#000000",
        "tv_bg": "#0D0D0D",
        "card_radius": "12px",
        "ok": "#4ADE80",
        "heading": "#FFFFFF",
        "danger": "#FF6B6B",
        "danger_hover": "#E05555",
        "warn": "#FBBF24",
        "toast_bg": "#111111",
        "web_bg": "#000000",
        "glass": False,
        "scheme": "dark",
    },
    "high-contrast": {
        "win_bg": "background-color: #000000;",
        "headerbar_bg": "background-color: #000000;",
        "header_text": "#FFFFFF",
        "subtitle": "#FFFFFF",
        "card_bg": "#000000",
        "border": "#FFFFFF",
        "text": "#FFFFFF",
        "muted": "#FFFFFF",
        "dim": "#E0E0E0",
        "entry_bg": "#000000",
        "entry_border": "#FFFFFF",
        "btn_bg": "#000000",
        "btn_text": "#FFFFFF",
        "btn_hover": "#333333",
        "btn_active": "#555555",
        "tab_hover": "#222222",
        "tree_hover": "#222222",
        "header_btn_bg": "#000000",
        "sel_backdrop_bg": "#FFFFFF",
        "sel_backdrop_ink": "#000000",
        "sel_bg": "#FFFF00",
        "sel_ink": "#000000",
        "tv_bg": "#000000",
        "card_radius": "4px",
        "ok": "#00FF00",
        "heading": "#FFFFFF",
        "danger": "#FF4040",
        "danger_hover": "#FF6060",
        "warn": "#FFFF00",
        "toast_bg": "#000000",
        "web_bg": "#000000",
        "glass": False,
        "scheme": "dark",
    },
    "paper": {
        "win_bg": "background-color: #F7F1E3;",
        "headerbar_bg": "background-color: #EFE6D2;",
        "header_text": "#3A2F24",
        "subtitle": "#6B5A48",
        "card_bg": "#FFFAF0",
        "border": "#E3D7C3",
        "text": "#3A2F24",
        "muted": "#6B5A48",
        "dim": "#806E5A",
        "entry_bg": "#FFFDF8",
        "entry_border": "#D8C9B0",
        "btn_bg": "#EFE6D2",
        "btn_text": "#4A3A28",
        "btn_hover": "#E6DAC4",
        "btn_active": "#DCCDB3",
        "tab_hover": "#EFE6D2",
        "tree_hover": "#F3EAD9",
        "header_btn_bg": "#F3EAD9",
        "sel_backdrop_bg": "#E8DCC8",
        "sel_backdrop_ink": "#3A2F24",
        "sel_bg": "${a_soft}",
        "sel_ink": "${a_ink}",
        "tv_bg": "#FFFAF0",
        "card_radius": "12px",
        "ok": "#4F7A3A",
        "heading": "#5A4632",
        "danger": "#A33A2A",
        "danger_hover": "#8A2F22",
        "warn": "#9A6A1F",
        "toast_bg": "#3A2F24",
        "web_bg": "#F7F1E3",
        "glass": False,
        "scheme": "light",
    },
}

# one template for every theme: tokens (${name}) are replaced per palette
_CSS_TEMPLATE = """
window { ${win_bg} color: ${text}; }
headerbar { ${headerbar_bg} background-image: none; border: none;
  box-shadow: none; }
/* .title/.subtitle are style classes on the headerbar's labels, not
   pseudo-classes: GTK3's parser aborts on `headerbar:subtitle`
   ("Invalid name of pseudo-class") and the window never opens */
headerbar .title { font-weight: 700; font-size: 105%; color: ${header_text}; }
headerbar .subtitle { color: ${subtitle}; font-size: 88%; }
.card {
  background-color: ${card_bg}; border-radius: ${card_radius};
  border: 1px solid ${border}; padding: 18px;
}
button {
  border-radius: 100px; padding: 6px 20px;
  background-color: ${btn_bg}; color: ${btn_text};
  background-image: none; border: none; text-shadow: none; box-shadow: none;
}
button:hover { background-color: ${btn_hover}; }
button:active { background-color: ${btn_active}; }
button.suggested-action { background-color: ${a_strong}; color: #FFFFFF; }
button.suggested-action:hover { background-color: ${a_pressed}; }
button.destructive-action { background-color: ${danger}; color: #FFFFFF; }
button.destructive-action:hover { background-color: ${danger_hover}; }
entry {
  border-radius: 12px; padding: 8px 12px;
  background-color: ${entry_bg}; background-image: none;
  border: 1px solid ${entry_border};
  box-shadow: none; color: ${text};
}
entry:focus { border: 1px solid ${a_strong}; }
combobox button.combo {
  border-radius: 12px; padding: 6px 12px;
  background-color: ${entry_bg}; background-image: none;
  border: 1px solid ${entry_border};
  box-shadow: none; color: ${text};
}
switch { background-color: ${btn_bg}; background-image: none; }
switch:checked { background-color: ${a_strong}; background-image: none; }
notebook header { background: transparent; border: none; box-shadow: none; }
notebook header tabs { background: transparent; }
notebook tab {
  border-radius: 100px; padding: 4px 18px; margin: 0 4px;
  background-color: transparent; background-image: none; color: ${muted};
  border: none; box-shadow: none; font-weight: 500;
}
notebook tab:hover { background-color: ${tab_hover}; }
notebook tab:checked { background-color: ${sel_bg}; color: ${sel_ink}; }
notebook stack { background: transparent; border: none; }
treeview { background-color: ${tv_bg}; background-image: none;
  color: ${text}; }
treeview:hover { background-color: ${tree_hover}; }
/* explicit selection styling: without it some system themes leave the
   selected row looking identical to the rest of the list. The .view class
   is required to out-specify Adwaita's `.view:selected` rule (a plain
   `treeview:selected` loses the cascade and the default blue shows). */
treeview.view:selected { background-color: ${sel_bg};
  background-image: none; color: ${sel_ink}; }
treeview.view:selected:backdrop { background-color: ${sel_backdrop_bg};
  color: ${sel_backdrop_ink}; }
label.drive-prog { color: ${muted}; font-size: 95%; }
label.drive-prog.ok { color: ${ok}; }
label.drive-prog.err { color: ${danger}; }
treeview header button {
  background-color: ${header_btn_bg}; background-image: none;
  border: none; box-shadow: none;
  border-radius: 10px; padding: 4px 8px;
  font-weight: 600; color: ${muted}; text-shadow: none;
}
scrolledwindow { border: none; }
label.dim { color: ${dim}; font-size: 92%; }
label.hint { color: ${muted}; font-size: 95%; }
label.error-text { color: ${danger}; }
label.section { font-weight: 700; color: ${header_text}; font-size: 105%; }
"""

# Extra depth for the decorative styles.  GTK3 has no backdrop blur, so the
# glass language comes from layered alpha, a specular rim and a soft shadow;
# the web dashboard adds real backdrop-filter on top of the same tokens.
_GLASS_CSS = """
.card { box-shadow: inset 0 1px 0 rgba(255,255,255,0.45),
  0 10px 26px rgba(0,0,0,0.12); }
button { box-shadow: inset 0 1px 0 rgba(255,255,255,0.30),
  0 1px 2px rgba(0,0,0,0.08);
  transition: background-color 140ms ease, box-shadow 140ms ease; }
button:hover { box-shadow: inset 0 1px 0 rgba(255,255,255,0.42),
  0 2px 7px rgba(0,0,0,0.12); }
entry { box-shadow: inset 0 1px 2px rgba(0,0,0,0.06); }
notebook tab:checked { box-shadow: inset 0 1px 0 rgba(255,255,255,0.35); }
treeview.view:selected { box-shadow: inset 0 1px 0 rgba(255,255,255,0.18); }
headerbar { box-shadow: 0 1px 0 rgba(255,255,255,0.10); }
"""

# GTK has no backdrop blur; "strong" leans on deeper rims and shadows so the
# panels read as thicker glass without changing the palette.
_GLASS_CSS_STRONG = """
.card { box-shadow: inset 0 1px 0 rgba(255,255,255,0.60),
  inset 0 -1px 0 rgba(0,0,0,0.08), 0 18px 40px rgba(0,0,0,0.20); }
button { box-shadow: inset 0 1px 0 rgba(255,255,255,0.45),
  0 2px 8px rgba(0,0,0,0.14); }
entry { box-shadow: inset 0 2px 4px rgba(0,0,0,0.10); }
notebook tab:checked { box-shadow: inset 0 1px 0 rgba(255,255,255,0.50); }
"""


# ---- color helpers (pure; used for custom and system accents) ----------
def _rgb(color):
    h = color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(c))) for c in rgb)


def _mix(a, b, t):
    """Linear mix: t=0 -> a, t=1 -> b."""
    ra, rb = _rgb(a), _rgb(b)
    return _hex(tuple(ra[i] + (rb[i] - ra[i]) * t for i in range(3)))


def _rgba(color, alpha):
    r, g, b = _rgb(color)
    return f"rgba({r},{g},{b},{alpha})"


def _luminance(color):
    def channel(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = _rgb(color)
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def _ensure_contrast(color, dark):
    """Nudge an arbitrary accent until it is visible on the surface."""
    lum = _luminance(color)
    if dark and lum < 0.28:
        return _mix(color, "#FFFFFF", 0.45)
    if not dark and lum > 0.55:
        return _mix(color, "#000000", 0.45)
    return color


def derive_accent(color, dark=False):
    """The five shades build_css needs, derived from one #RRGGBB value."""
    color = _ensure_contrast(color, dark)
    if dark:
        strong = _mix(color, "#FFFFFF", 0.18)
        pressed = _mix(color, "#FFFFFF", 0.34)
        soft = _mix(color, "#000000", 0.55)
        ink = "#FFFFFF"
    else:
        strong = color
        pressed = _mix(color, "#000000", 0.18)
        soft = _mix(color, "#FFFFFF", 0.80)
        ink = _mix(color, "#000000", 0.72)
    return {"strong": strong, "pressed": pressed, "soft": soft,
            "ink": ink, "rgba": _rgba(color, 0.35)}


def valid_accent(accent):
    """True for a preset name, 'system', or a #RRGGBB value."""
    return (accent in ACCENTS or accent == "system"
            or bool(_HEX_RE.match(accent or "")))


def accent_palette(accent, theme="light"):
    """Resolve an accent choice to the five CSS shades."""
    if accent == "system":
        accent = system_accent()
    if accent in ACCENTS:
        return ACCENTS[accent]
    if _HEX_RE.match(accent or ""):
        return derive_accent(accent, is_dark(theme))
    return ACCENTS["blue"]


# ---- desktop accent detection -----------------------------------------
def _kde_config_text():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config")
    try:
        with open(os.path.join(base, "kdeglobals"), encoding="utf-8",
                  errors="replace") as fh:
            return fh.read()
    except OSError:
        return None


def _kde_selection_color():
    """KDE's selection/accent colour as #RRGGBB, or None."""
    text = _kde_config_text()
    if not text:
        return None
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        key, sep, value = line.partition("=")
        if sep and section == "Colors:Selection" \
                and key.strip() == "BackgroundNormal":
            try:
                r, g, b = (int(part) for part in value.split(",")[:3])
            except (TypeError, ValueError):
                return None
            return _hex((r, g, b))
    return None


def system_accent():
    """The desktop's accent colour, or a neutral blue fallback."""
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib
        value = GLib.Settings.new("org.gnome.desktop.interface") \
            .get_string("accent-color")
        if value in GNOME_ACCENTS:
            return GNOME_ACCENTS[value]
    except Exception:
        pass
    return _kde_selection_color() or ACCENTS["blue"]["strong"]


def _decl_value(decl, prop):
    """Pull one property out of a 'prop: value;' declaration string."""
    for part in (decl or "").split(";"):
        name, sep, value = part.partition(":")
        if sep and name.strip() == prop:
            return value.strip()
    return ""


def _web_vars(key, pal):
    """CSS custom properties for one theme, as a declaration block body."""
    dark = key in DARK_THEMES
    bg = _decl_value(pal["win_bg"], "background-color") \
        or pal.get("web_bg") or "#FFFFFF"
    bg_image = _decl_value(pal["win_bg"], "background-image") or "none"
    accent, press = ACCENTS_WEB["blue"]["dark" if dark else "light"]
    soft = "rgba(110,168,255,0.35)" if dark else ACCENTS["blue"]["soft"]
    ink = "#FFFFFF" if dark else ACCENTS["blue"]["ink"]
    rgba = "rgba(110,168,255,0.35)" if dark else ACCENTS["blue"]["rgba"]
    card_solid = pal.get("card_solid") or (
        ("#FFFFFF" if not dark else "#1E2530") if pal.get("glass")
        else pal["card_bg"])
    shadow = ("0 12px 30px rgba(0,0,0,0.55)" if dark
              else "0 12px 30px rgba(16,35,63,0.16)")
    values = {
        "bg": bg,
        "bg-image": bg_image,
        "card": pal["card_bg"],
        "card-solid": card_solid,
        "ink": pal["text"],
        "navy": pal.get("heading", pal["header_text"]),
        "line": pal["border"],
        "muted": pal["muted"],
        "danger": pal.get("danger", "#B3261E"),
        "ok": pal.get("ok", "#146C2E"),
        "warn": pal.get("warn", "#8A5A12"),
        "radius": pal["card_radius"],
        "shadow": shadow,
        "accent": accent,
        "accent-press": press,
        "accent-soft": soft,
        "accent-ink": ink,
        "accent-rgba": rgba,
        "glass-panel": pal["card_bg"],
        "glass-panel-strong": pal["entry_bg"],
        "glass-input": pal["entry_bg"],
        "glass-hover": pal["tree_hover"],
        "glass-toast": pal.get("toast_bg", pal["header_text"]),
        "glass-blur": "22px",
        "glass-blur-strong": "32px",
        "glass-noise": "0.035",
    }
    return "".join(f"--{name}:{value};" for name, value in values.items()) \
        + f"color-scheme:{pal.get('scheme', 'light')};"


def web_theme_css():
    """The dashboard's generated theme.css (pure; served by the app)."""
    blocks = []
    for key in THEMES:
        if key == "system":
            continue
        blocks.append(':root[data-theme="%s"]{%s}'
                      % (key, _web_vars(key, _PALETTES[key])))
    blocks.append(':root[data-theme="system"]{%s}'
                  % _web_vars("light", _PALETTES["light"]))
    blocks.append('@media (prefers-color-scheme: dark){'
                  ':root[data-theme="system"]{%s}}'
                  % _web_vars("dark", _PALETTES["dark"]))
    return "\n".join(blocks)


def manifest():
    """Metadata for the dashboard: theme keys/labels, groups and accents."""
    themes = []
    for group, keys in THEME_GROUPS:
        for key in keys:
            themes.append({
                "key": key,
                "label": THEME_LABELS[key],
                "group": group,
                "dark": None if key == "system" else key in DARK_THEMES,
                "glass": bool(_PALETTES[key].get("glass", False))
                if key != "system" else False,
            })
    return {
        "themes": themes,
        "groups": [{"label": g, "keys": list(k)} for g, k in THEME_GROUPS],
        "accents": {name: {"light": list(v["light"]),
                           "dark": list(v["dark"])}
                    for name, v in ACCENTS_WEB.items()},
        "accent_names": list(ACCENTS),
        "system_accent": system_accent(),
        "legacy": dict(LEGACY_THEMES),
    }


def _kde_prefers_dark():
    """Read KDE's color scheme (None when there is no KDE config).

    KDE Plasma does not publish GNOME's color-scheme setting, so on a KDE
    desktop the System theme used to fall through to a light palette even
    with Breeze Dark selected. kdeglobals carries the scheme name and the
    actual window background colour; either is enough to decide.
    """
    text = _kde_config_text()
    if text is None:
        return None
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        key, sep, value = line.partition("=")
        if not sep:
            continue
        key, value = key.strip(), value.strip()
        if section == "General" and key == "ColorScheme":
            low = value.lower()
            if "dark" in low:
                return True
            if "light" in low:
                return False
        if section == "Colors:Window" and key == "BackgroundNormal":
            try:
                r, g, b = (int(part) for part in value.split(",")[:3])
            except (TypeError, ValueError):
                continue
            return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 128
    return None


def system_prefers_dark():
    """Best-effort desktop dark-mode detection (False when unsure).

    GNOME 42+ exposes color-scheme in org.gnome.desktop.interface; KDE
    exposes its choice in kdeglobals; other desktops fall back to GTK_THEME
    / XDG_CURRENT_DESKTOP name hints.
    """
    # On Plasma, ask KDE first: the GNOME schema may be installed with a
    # default value and would otherwise mask the user's Breeze Dark choice.
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    if "KDE" in desktop or "PLASMA" in desktop:
        kde = _kde_prefers_dark()
        if kde is not None:
            return kde
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib
        value = GLib.Settings.new("org.gnome.desktop.interface") \
            .get_string("color-scheme")
        if value == "prefer-dark":
            return True
        if value == "prefer-light":
            return False
    except Exception:
        pass
    kde = _kde_prefers_dark()
    if kde is not None:
        return kde
    hint = f"{os.environ.get('GTK_THEME', '')} " \
           f"{os.environ.get('XDG_CURRENT_DESKTOP', '')}".lower()
    return "dark" in hint


def canonical(theme):
    """Return the canonical theme key, or None for an unknown value.

    Legacy keys (glass, graphite) are translated to their dark variant so
    configs written before the light/dark split keep working.
    """
    key = LEGACY_THEMES.get(theme, theme)
    return key if key in THEMES else None


def resolve(theme):
    """Map 'system' to the concrete light/dark palette; pass others through."""
    key = canonical(theme) or "light"
    if key == "system":
        return "dark" if system_prefers_dark() else "light"
    return key


def is_dark(theme):
    """True when the resolved look needs the dark gtk-application flag."""
    return resolve(theme) in DARK_THEMES


def build_css(theme, accent, glass_intensity="soft"):
    """Full GTK CSS for the given theme + accent (pure — testable headless)."""
    key = resolve(theme)
    pal = dict(_PALETTES.get(key, _PALETTES["light"]))
    acc = accent_palette(accent, key)
    pal["a_strong"] = acc["strong"]
    pal["a_pressed"] = acc["pressed"]
    pal["a_soft"] = acc["soft"]
    pal["a_ink"] = acc["ink"]
    pal["a_rgba"] = acc["rgba"]
    css = _CSS_TEMPLATE
    for name, value in pal.items():
        css = css.replace("${%s}" % name, str(value))
    if pal.get("glass") and glass_intensity != "off":
        css += _GLASS_CSS
        if glass_intensity == "strong":
            css += _GLASS_CSS_STRONG
    return css + _SWATCH_CSS


_provider = None


def apply(theme, accent, glass_intensity="soft"):
    """Push the theme onto the default GTK screen (imports GTK lazily).

    Keeps ONE provider alive for the process and reloads it on every call:
    stacking a new provider per switch would leak style contexts.
    """
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk
    settings = Gtk.Settings.get_default()
    settings.set_property("gtk-application-prefer-dark-theme", is_dark(theme))
    css = build_css(theme, accent, glass_intensity)
    global _provider
    if _provider is None:
        _provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), _provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    try:
        _provider.load_from_data(css.encode("utf-8"))
    except GLib.GError as exc:
        # a rule rejected by some parser/theme build must not keep the
        # app from launching — fall back to the system theme styling
        print(f"warning: custom CSS rejected ({exc}); using theme defaults",
              file=sys.stderr)
    return css
