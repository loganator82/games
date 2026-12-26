"""Dress a pygbag-generated index.html in the Arcade's look (dark theme, start screen, back button).

Run after every pygbag build:  python tools/decorate_pygbag.py bike-race/index.html bike-race
The page must be 'bike-race/index.html' style: one folder below the site root, with games.js there.
"""
import sys, pathlib, re

page, slug = pathlib.Path(sys.argv[1]), sys.argv[2]
s = page.read_text(encoding="utf-8")
if "arcade-play.js" in s:
    sys.exit("already decorated")
assert s.count("</head>") == 1, "unexpected page layout"
s = s.replace('platform.document.body.style.background = "#7f7f7f"', 'platform.document.body.style.background = "#07171e"')
inject = ('<link rel="stylesheet" href="../arcade-play.css">'
          '<script src="../games.js"></script>'
          '<script src="../analytics.js"></script>'
          f'<script src="../arcade-play.js" data-game="{slug}" defer></script>')
if len(sys.argv) > 3:       # tilt sensor and swipe settings for phones
    inject = pathlib.Path(sys.argv[3]).read_text(encoding="utf-8") + inject
s = s.replace("</head>", inject + "</head>")
s = re.sub(r"<title>.*?</title>", lambda m: m.group(0), s)
page.write_text(s, encoding="utf-8")
print("decorated", page)
