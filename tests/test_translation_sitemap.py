import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.update_translation_sitemap import NS, SITE, sync_sitemap


class TranslationSitemapTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)
        self.sitemap = self.root / "sitemap.xml"
        self.sitemap.write_text(
            f'<urlset xmlns="{NS}"><url><loc>{SITE}/</loc>'
            '<priority>1.0</priority></url></urlset>', encoding="utf-8"
        )
        self.registry = {
            "languages": {"es": {"path": "/es/"}, "fa": {"path": "/fa/"}},
            "reports": {},
        }
        self.page("/es/")
        self.page("/fa/")

    def page(self, path, html="<html><head></head><body>Report</body></html>"):
        target = self.root / path.strip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")

    def report(self, rid, editions, status="published"):
        self.registry["reports"][rid] = {"status": status, "translations": editions}

    def run_sync(self):
        (self.root / "translations.json").write_text(
            json.dumps(self.registry), encoding="utf-8"
        )
        return sync_sitemap(self.root)

    def urls(self):
        return [node.text for node in ET.parse(self.sitemap).iter(f"{{{NS}}}loc")]

    def test_backfill_then_future_translation(self):
        self.page("/es/1/")
        self.page("/fa/1/")
        self.report("1", {"es": "/es/1/", "fa": "/fa/1/"})
        self.assertEqual(len(self.run_sync()), 4)
        self.assertEqual(len(self.urls()), 5)
        self.assertEqual(ET.parse(self.sitemap).findtext(f".//{{{NS}}}priority"), "1.0")
        previous = self.sitemap.read_bytes()
        self.assertEqual(self.run_sync(), [])
        self.assertEqual(self.sitemap.read_bytes(), previous)
        self.page("/es/2027-001/")
        self.report("2027-001", {"es": "/es/2027-001/"})
        self.assertEqual(self.run_sync(), [SITE + "/es/2027-001/"])
        self.assertEqual(len(set(self.urls())), 6)
        self.assertEqual(self.run_sync(), [])

    def test_ineligible_paths_not_published(self):
        self.report("draft", {"es": "/es/draft/"}, "draft")
        self.page("/es/draft/")
        self.report("missing", {"es": "/es/missing/"})
        self.report("redirect", {"es": "/es/redirect/"})
        self.page("/es/redirect/", '<meta http-equiv="refresh" content="0;url=/es/">')
        self.report("noindex", {"es": "/es/noindex/"})
        self.page("/es/noindex/", '<meta name="robots" content="nofollow, noindex">')
        self.report("canonical", {"es": "/es/canonical/"})
        self.page("/es/canonical/", '<link rel="canonical" href="/es/">')
        self.report("bad", {"es": "https://example.com/es/bad/"})
        self.report("traversal", {"es": "/es/../"})
        self.report("self", {"es": "/es/self/"})
        self.page("/es/self/", '<link rel="canonical" href="/es/self/">')
        self.assertEqual(set(self.run_sync()), {SITE + "/es/", SITE + "/fa/", SITE + "/es/self/"})
        self.assertEqual(len(self.urls()), 4)

    def test_duplicate_source_paths_generate_one_url(self):
        self.page("/es/1/")
        self.report("1", {"es": "/es/1/"})
        self.report("2", {"es": "/es/1/"})
        self.run_sync()
        self.assertEqual(self.urls().count(SITE + "/es/1/"), 1)


if __name__ == "__main__":
    unittest.main()
