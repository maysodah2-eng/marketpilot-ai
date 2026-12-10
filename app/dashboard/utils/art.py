"""
Illustrations (drawn as SVG code, so they are sharp at any size and need no image files).

* login_hero()      big picture on the login / sign-up screen
* header_art(kind)  small picture in the colored header of each page
* empty_art()       friendly picture for empty screens
"""

INDIGO, INDIGO_2, INDIGO_SOFT = "#0F5C52", "#00897B", "#E2F0EB"
ORANGE, TEAL, ROSE, INK = "#7A9E00", "#00897B", "#E0457B", "#0F172A"


def _flat(svg: str) -> str:
    """Put the SVG on one line: blank lines would break Streamlit's markdown."""
    return " ".join(line.strip() for line in svg.splitlines() if line.strip())


def _sparkle(x: float, y: float, s: float = 6, color: str = "#fff", opacity: float = .9) -> str:
    return (f"<path d='M{x} {y - s} Q{x} {y} {x + s} {y} Q{x} {y} {x} {y + s} Q{x} {y} {x - s} {y} Q{x} {y} {x} {y - s}Z' "
            f"fill='{color}' opacity='{opacity}'/>")


def login_hero() -> str:
    """Floating dashboard cards, a paper plane (the 'pilot') and an agent message."""
    return _flat(f"""
<svg viewBox="0 0 480 420" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="MarketPilot dashboard illustration" style="width:100%;height:auto;direction:ltr">
  <defs>
    <linearGradient id="bar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{INDIGO}"/><stop offset="1" stop-color="{INDIGO_2}"/></linearGradient>
    <filter id="sh" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="10" stdDeviation="12" flood-color="#0F172A" flood-opacity=".25"/></filter>
  </defs>
  <circle cx="410" cy="70" r="80" fill="#fff" opacity=".07"/>
  <circle cx="60" cy="360" r="100" fill="#fff" opacity=".06"/>
  <path d="M30 120 Q 70 70 120 66" fill="none" stroke="#fff" stroke-opacity=".55" stroke-width="2" stroke-dasharray="5 7"/>
  <g transform="translate(118 40) rotate(-12)"><path d="M0 26 L64 0 L44 56 L30 36Z" fill="#fff"/><path d="M30 36 L64 0 L22 30Z" fill="{INDIGO_SOFT}"/></g>

  <g filter="url(#sh)">
    <rect x="70" y="110" width="310" height="200" rx="20" fill="#fff"/>
  </g>
  <rect x="94" y="132" width="92" height="10" rx="5" fill="{INDIGO_SOFT}"/>
  <rect x="94" y="150" width="140" height="8" rx="4" fill="#F1F5F9"/>
  <line x1="94" y1="282" x2="356" y2="282" stroke="#F1F5F9" stroke-width="2"/>
  <rect x="98"  y="236" width="20" height="46"  rx="6" fill="url(#bar)" opacity=".55"/>
  <rect x="128" y="206" width="20" height="76"  rx="6" fill="url(#bar)" opacity=".75"/>
  <rect x="158" y="222" width="20" height="60"  rx="6" fill="url(#bar)" opacity=".6"/>
  <rect x="188" y="182" width="20" height="100" rx="6" fill="url(#bar)"/>
  <rect x="218" y="198" width="20" height="84"  rx="6" fill="url(#bar)" opacity=".8"/>
  <polyline points="258,262 282,240 306,250 330,212 354,196" fill="none" stroke="{ORANGE}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="354" cy="196" r="7" fill="{ORANGE}" stroke="#fff" stroke-width="3"/>

  <g filter="url(#sh)"><rect x="318" y="56" width="148" height="76" rx="16" fill="#fff"/></g>
  <circle cx="344" cy="94" r="15" fill="#D1FAE5"/>
  <path d="M337 99 L344 90 L351 99 M344 90 V102" fill="none" stroke="{TEAL}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="368" y="96" font-family="Almarai, sans-serif" font-size="22" font-weight="800" fill="{INK}">+24%</text>
  <rect x="368" y="106" width="70" height="7" rx="3.5" fill="#F1F5F9"/>

  <g filter="url(#sh)"><rect x="22" y="262" width="124" height="124" rx="18" fill="#fff"/></g>
  <circle cx="84" cy="324" r="34" fill="none" stroke="{INDIGO_SOFT}" stroke-width="13"/>
  <circle cx="84" cy="324" r="34" fill="none" stroke="{INDIGO}" stroke-width="13" stroke-dasharray="140 214" stroke-linecap="round" transform="rotate(-90 84 324)"/>
  <circle cx="84" cy="324" r="34" fill="none" stroke="{ORANGE}" stroke-width="13" stroke-dasharray="38 214" stroke-dashoffset="-150" stroke-linecap="round" transform="rotate(-90 84 324)"/>

  <g filter="url(#sh)"><rect x="300" y="300" width="166" height="74" rx="18" fill="#fff"/></g>
  <circle cx="330" cy="337" r="16" fill="{INDIGO}"/>
  <path d="M323 337 l5 5 l9 -10" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
  <rect x="356" y="322" width="90" height="9" rx="4.5" fill="{INDIGO_SOFT}"/>
  <rect x="356" y="338" width="70" height="8" rx="4" fill="#F1F5F9"/>
  <rect x="356" y="352" width="50" height="8" rx="4" fill="#F1F5F9"/>
  {_sparkle(52, 60, 8)}{_sparkle(450, 200, 6)}{_sparkle(250, 30, 5, opacity=.7)}{_sparkle(200, 392, 7, opacity=.8)}
</svg>""")


_HEADER = {
    # dashboard: chart card with bars and a rising line
    "dashboard": """
  <rect x="26" y="18" width="150" height="92" rx="16" fill="#fff" fill-opacity=".16" stroke="#fff" stroke-opacity=".4"/>
  <rect x="44" y="70" width="14" height="26" rx="4" fill="#fff" fill-opacity=".55"/>
  <rect x="66" y="52" width="14" height="44" rx="4" fill="#fff" fill-opacity=".75"/>
  <rect x="88" y="62" width="14" height="34" rx="4" fill="#fff" fill-opacity=".6"/>
  <rect x="110" y="40" width="14" height="56" rx="4" fill="#fff"/>
  <polyline points="44,48 74,36 100,42 150,24" fill="none" stroke="#FCD34D" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="150" cy="24" r="5" fill="#FCD34D"/>""",
    # project setup: a little storefront
    "setup": """
  <rect x="48" y="50" width="108" height="62" rx="8" fill="#fff" fill-opacity=".18" stroke="#fff" stroke-opacity=".45"/>
  <path d="M40 30 H164 L172 52 Q 159 64 146 52 Q 133 64 120 52 Q 107 64 94 52 Q 81 64 68 52 Q 55 64 42 52 L32 52Z" fill="#fff" fill-opacity=".85"/>
  <path d="M68 52 Q 81 64 94 52 M120 52 Q 133 64 146 52" fill="none" stroke="#FCD34D" stroke-width="3"/>
  <rect x="62" y="70" width="34" height="42" rx="5" fill="#fff" fill-opacity=".55"/>
  <rect x="108" y="70" width="36" height="24" rx="5" fill="#fff" fill-opacity=".35"/>
  <circle cx="90" cy="92" r="2.5" fill="#0F5C52"/>""",
    # data input: spreadsheet with a plus badge
    "data": """
  <rect x="30" y="20" width="130" height="90" rx="14" fill="#fff" fill-opacity=".16" stroke="#fff" stroke-opacity=".4"/>
  <rect x="30" y="20" width="130" height="22" rx="14" fill="#fff" fill-opacity=".45"/>
  <g fill="#fff" fill-opacity=".7"><rect x="44" y="52" width="34" height="8" rx="4"/><rect x="86" y="52" width="58" height="8" rx="4"/>
  <rect x="44" y="70" width="34" height="8" rx="4"/><rect x="86" y="70" width="44" height="8" rx="4"/>
  <rect x="44" y="88" width="34" height="8" rx="4"/><rect x="86" y="88" width="52" height="8" rx="4"/></g>
  <circle cx="160" cy="98" r="20" fill="#FCD34D"/>
  <path d="M160 88 V108 M150 98 H170" stroke="#fff" stroke-width="4" stroke-linecap="round"/>""",
    # content approval: checklist card
    "approval": """
  <rect x="38" y="14" width="124" height="98" rx="16" fill="#fff" fill-opacity=".16" stroke="#fff" stroke-opacity=".4"/>
  <circle cx="62" cy="40" r="10" fill="#6EE7B7"/><path d="M57 40 l4 4 l7 -8" fill="none" stroke="#065F46" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
  <rect x="80" y="36" width="64" height="8" rx="4" fill="#fff" fill-opacity=".8"/>
  <circle cx="62" cy="64" r="10" fill="#6EE7B7"/><path d="M57 64 l4 4 l7 -8" fill="none" stroke="#065F46" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
  <rect x="80" y="60" width="50" height="8" rx="4" fill="#fff" fill-opacity=".8"/>
  <circle cx="62" cy="88" r="10" fill="none" stroke="#fff" stroke-opacity=".8" stroke-width="2.5"/>
  <rect x="80" y="84" width="58" height="8" rx="4" fill="#fff" fill-opacity=".5"/>""",
    # overview: paper plane flying over a rising chart
    "home": """
  <path d="M20 100 Q 60 96 80 80 T 150 50" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width="2" stroke-dasharray="4 6"/>
  <rect x="30" y="76" width="16" height="30" rx="4" fill="#fff" fill-opacity=".35"/>
  <rect x="54" y="62" width="16" height="44" rx="4" fill="#fff" fill-opacity=".5"/>
  <rect x="78" y="70" width="16" height="36" rx="4" fill="#fff" fill-opacity=".4"/>
  <rect x="102" y="48" width="16" height="58" rx="4" fill="#fff" fill-opacity=".6"/>
  <g transform="translate(130 18) rotate(-14)"><path d="M0 18 L46 0 L32 40 L22 26Z" fill="#fff"/><path d="M22 26 L46 0 L16 21Z" fill="#C6F36B"/></g>""",
}


def header_art(kind: str) -> str:
    body = _HEADER.get(kind, _HEADER["dashboard"])
    return _flat(f"<svg viewBox='0 0 200 124' xmlns='http://www.w3.org/2000/svg' aria-hidden='true' style='direction:ltr'>{body}"
                 f"{_sparkle(18, 22, 5)}{_sparkle(184, 108, 6, opacity=.7)}</svg>")


def empty_art() -> str:
    """An open box with a sparkle: 'nothing here yet'."""
    return _flat(f"""
<svg viewBox="0 0 160 110" xmlns="http://www.w3.org/2000/svg" aria-hidden="true" style="width:120px;height:auto;direction:ltr">
  <ellipse cx="80" cy="100" rx="52" ry="7" fill="{INDIGO}" opacity=".25"/>
  <path d="M38 50 L80 36 L122 50 L80 64Z" fill="#C6F36B"/>
  <path d="M38 50 V86 L80 100 V64Z" fill="{INDIGO_2}"/>
  <path d="M122 50 V86 L80 100 V64Z" fill="{INDIGO}"/>
  <path d="M38 50 L24 38 L66 24 L80 36Z" fill="#B5E852"/>
  <path d="M122 50 L136 38 L94 24 L80 36Z" fill="#B5E852"/>
  {_sparkle(80, 14, 7, ORANGE, 1)}{_sparkle(130, 18, 4, INDIGO_2, 1)}{_sparkle(32, 20, 4, INDIGO_2, 1)}
</svg>""")


LOGO_MARK = _flat("""<svg viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg">
  <rect width="40" height="40" rx="12" fill="#C6F36B"/>
  <path d="M8 27 L15 18 L21 23 L31 12" fill="none" stroke="#0B3B36" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M24 12 H31 V19" fill="none" stroke="#0B3B36" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>
</svg>""")

# the rising "growth" line (lime -> lavender) used on the login hero and the page headers.
# The path passes exactly through every point in _GROWTH_STOPS (they are the joints of the curve), so anything
# placed on those points sits ON the line. Points are in the 520 x 300 drawing; GROWTH_POINTS gives them as % of it.
_W, _H = 520, 300
_GROWTH_STOPS = [(120, 150), (270, 80), (392, 26), (450, 172)]   # where the 4 agents sit
GROWTH_END = (500, 52)                                           # the globe: "next stop, the world"
_GROWTH_PATH = ("M10 290 C 60 200, 90 140, 120 150 S 160 232, 192 205 S 240 72, 270 80 S 302 165, 325 152 "
                "S 362 22, 392 26 S 425 192, 450 172 S 482 95, 500 52")
GROWTH_POINTS = [(round(x / _W * 100, 2), round(y / _H * 100, 2)) for x, y in _GROWTH_STOPS]
GROWTH_END_PCT = (round(GROWTH_END[0] / _W * 100, 2), round(GROWTH_END[1] / _H * 100, 2))


def growth_line(compact: bool = False) -> str:
    """A wavy line that climbs from bottom-left to top-right (time always runs left -> right).
    The full version leaves the end free for a globe badge (placed in HTML); the compact one ends in a lime dot."""
    width = 7 if compact else 6
    glow = "" if compact else f"<path class='mp-draw' pathLength='1' d='{_GROWTH_PATH}' fill='none' stroke='#C6F36B' stroke-opacity='.18' stroke-width='18' stroke-linecap='round'/>"
    ex, ey = GROWTH_END
    end = (f"<circle cx='{ex}' cy='{ey}' r='16' fill='#C6F36B' fill-opacity='.25'/><circle cx='{ex}' cy='{ey}' r='9' fill='#C6F36B'/>"
           if compact else "")
    return _flat(f"""
<svg viewBox="0 0 {_W} {_H}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"
     preserveAspectRatio="{'xMaxYMax meet' if compact else 'none'}" style="width:100%;height:100%;direction:ltr;overflow:visible">
  <defs><linearGradient id="gl{int(compact)}" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#C6F36B"/><stop offset=".55" stop-color="#C6F36B"/><stop offset="1" stop-color="#D9D3FF"/></linearGradient></defs>
  {glow}
  <path class="mp-draw" pathLength="1" d="{_GROWTH_PATH}" fill="none" stroke="url(#gl{int(compact)})" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>
  {end}
</svg>""")
