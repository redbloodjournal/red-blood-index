"""Add indexable, published multilingual pages to the existing XML sitemap."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://redbloodjournal.com"
NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
Q = f"{{{NS}}}"
ET.register_namespace("", NS)


class Indexability(HTMLParser):
    """Recognize explicit redirects, noindex directives and canonical URLs."""

    def __init__(self):
        super().__init__()
        self.redirect = False
        self.noindex = False
        self.canonicals = []

    def handle_starttag(self, tag, attrs):
        attrs = {key: value or "" for key, value in attrs}
        if tag == "meta":
            if attrs.get("http-equiv", "").strip().lower() == "refresh":
                self.redirect = True
            if attrs.get("name", "").lower() in {"robots", "googlebot"}:
                tokens = re.split(r"[\s,]+", attrs.get("content", "").lower())
                self.noindex |= any(token in {"noindex", "none"} for token in tokens)
        elif tag == "link" and "canonical" in attrs.get("rel", "").lower().split():
            self.canonicals.append(attrs.get("href", ""))


def candidates(registry):
    """Read only declared language landing pages and published edition paths."""
    languages = registry["languages"]
    for code, lang in languages.items():
        if re.fullmatch(r"[a-z][a-z-]*", code) and lang["path"] == f"/{code}/":
            yield lang["path"]
    for report in registry["reports"].values():
        if report.get("status") != "published":
            continue
        for code, path in report.get("translations", {}).items():
            if (code in languages and re.fullmatch(r"[a-z][a-z-]*", code)
                    and isinstance(path, str)
                    and re.fullmatch(rf"/{re.escape(code)}/[A-Za-z0-9_-]+/", path)):
                yield path
            else:
                print(f"Skipping invalid translation path: {path!r}")


def indexable(root, path):
    page = root / path.strip("/") / "index.html"
    if not page.is_file() or not page.resolve().is_relative_to(root.resolve()):
        return False
    checks = Indexability()
    checks.feed(page.read_text(encoding="utf-8"))
    url = SITE + path
    return not (checks.redirect or checks.noindex or any(
        not href or urljoin(url, href) != url for href in checks.canonicals
    ))


def sync_sitemap(root=ROOT):
    registry = json.loads((root / "translations.json").read_text(encoding="utf-8"))
    sitemap = root / "sitemap.xml"
    tree = ET.parse(sitemap, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    document = tree.getroot()
    if document.tag != Q + "urlset":
        raise ValueError("Expected a sitemap urlset")
    entries = [node.findtext(Q + "loc") for node in document.findall(Q + "url")]
    if any(not url for url in entries) or len(entries) != len(set(entries)):
        raise ValueError("Existing sitemap contains empty or duplicate URLs")

    existing = set(entries)
    additions = []
    for path in sorted(set(candidates(registry))):
        url = SITE + path
        if url in existing:
            continue
        if not indexable(root, path):
            print(f"Skipping missing or non-indexable page: {path}")
            continue
        entry = ET.SubElement(document, Q + "url")
        ET.SubElement(entry, Q + "loc").text = url
        existing.add(url)
        additions.append(url)

    if additions:
        ET.indent(tree, space="  ")
        # Replace only after rendering and parsing the complete new document.
        payload = ET.tostring(document, encoding="utf-8", xml_declaration=True) + b"\n"
        ET.fromstring(payload)
        temp = sitemap.with_suffix(".xml.tmp")
        temp.write_bytes(payload)
        temp.replace(sitemap)

    print(f"Sitemap: {len(entries)} previous URLs, {len(additions)} added, "
          f"{len(existing)} total.")
    return additions


if __name__ == "__main__":
    sync_sitemap()
