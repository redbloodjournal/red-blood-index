"""Refresh poll cards and keep navigation available on every local HTML page."""
import json
import re
from html import escape
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
LINKS = [["/","Home"],["/#latest","Latest"],["/#categories","Categories"],["/#library","All Reports"],["/#start","Start Here"],["/courses/","Courses"],["/music/","Music"],["/polls/","Polls"],["/#languages","Languages"],["/about/","About"],["/contact/","Contact"]]
SECONDARY = "<nav class=\"rbj-global-links\" aria-label=\"Site navigation\" style=\"display:flex;flex-wrap:wrap;gap:8px 16px;padding:10px 14px;margin:auto;max-width:1180px;font-size:13px;color:inherit;border-bottom:1px solid var(--line,#3A3A3A)\"><a href=\"/\">Home</a> <a href=\"/#latest\">Latest</a> <a href=\"/#categories\">Categories</a> <a href=\"/#library\">All Reports</a> <a href=\"/#start\">Start Here</a> <a href=\"/courses/\">Courses</a> <a href=\"/music/\">Music</a> <a href=\"/polls/\">Polls</a> <a href=\"/#languages\">Languages</a> <a href=\"/about/\">About</a> <a href=\"/contact/\">Contact</a></nav>"
STYLE = "<style id=\"rbj-nav-responsive\">.navlinks{overflow-x:auto;white-space:nowrap;min-width:0}@media(max-width:760px){.navlinks{display:flex;width:100%;margin-left:0;overflow-x:auto}.nav{height:auto;min-height:68px;flex-wrap:wrap;padding:10px 0}}</style>"

def card(p):
    url = urlparse(p["url"])
    if url.scheme != "https" or url.hostname not in ("youtube.com", "www.youtube.com") or not re.fullmatch(r"/post/[A-Za-z0-9_-]+", url.path):
        raise ValueError("Invalid YouTube post link")
    options = "".join("<li>" + escape(o) + "</li>" for o in p["options"])
    return ('<article class="rbj-poll-card"><div class="eyebrow">Community poll · ' +
            escape(p["date"]) + '</div><h3>' + escape(p["question"]) +
            '</h3><ul>' + options + '</ul><a class="rbj-poll-vote" href="' +
            escape(p["url"], quote=True) + '" target="_blank" rel="noopener noreferrer">Vote on YouTube ↗</a></article>')

def update_nav(text, path):
    if path in (ROOT / "index.html", ROOT / "polls/index.html"):
        return text
    if re.search(r'<nav class="navlinks"(?:\s[^>]*)?>', text):
        def full_nav(match):
            old = match.group(0)
            anchors = []
            for url, label in LINKS:
                current = re.search(r'<a\b[^>]*href="' + re.escape(url) + r'"[^>]*aria-current="page"', old)
                anchors.append('<a href="' + url + '"' + (' aria-current="page"' if current else '') + '>' + label + '</a>')
            return '<nav class="navlinks" aria-label="Main navigation">' + " ".join(anchors) + '</nav>'
        text = re.sub(r'<nav class="navlinks"(?:\s[^>]*)?>[\s\S]*?</nav>', full_nav, text, count=1)
        if '/assets/site.css' not in text and 'id="rbj-nav-responsive"' not in text:
            text = text.replace("</head>", STYLE + "</head>", 1)
        return text
    if 'class="rbj-global-links"' in text:
        return text
    if re.search(r'</header\s*>', text, re.I):
        return re.sub(r'</header\s*>', lambda m: m.group(0) + "\n" + SECONDARY, text, count=1, flags=re.I)
    if re.search(r'<body\b[^>]*>', text, re.I):
        return re.sub(r'<body\b[^>]*>', lambda m: m.group(0) + "\n" + SECONDARY, text, count=1, flags=re.I)
    raise ValueError(f"No navigation insertion point: {path}")

def main():
    data = json.loads((ROOT / "polls.json").read_text(encoding="utf-8"))
    if not data:
        raise ValueError("At least one poll required")
    cards = [card(p) for p in sorted(data, key=lambda p: p["date"], reverse=True)]
    changes = {}
    for path in ROOT.rglob("*.html"):
        if any(part.startswith(".") for part in path.relative_to(ROOT).parts):
            continue
        old = path.read_text(encoding="utf-8")
        new = update_nav(old, path)
        if path == ROOT / "index.html":
            new, count = re.subn(r'<article class="rbj-poll-card">[\s\S]*?</article>', lambda m: cards[0], new, count=1)
            if count != 1:
                raise ValueError("Missing homepage poll card")
        if path == ROOT / "polls/index.html":
            new, count = re.subn(r'(<section aria-label="Community poll archive">)[\s\S]*?(</section>)', lambda m: m.group(1) + "".join(cards) + m.group(2), new, count=1)
            if count != 1:
                raise ValueError("Missing poll archive section")
        if 'href="/polls/"' not in new:
            raise ValueError(f"Missing Polls link: {path}")
        if new != old:
            changes[path] = new
    for path, text in changes.items():
        path.write_text(text, encoding="utf-8")
    print(f"Updated {len(changes)} HTML pages")

if __name__ == "__main__":
    main()
