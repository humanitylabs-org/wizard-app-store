"""The page's key links open the dashboard tab where that key is made (#43)."""
import re
import unittest
from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "web" / "index.html"


class KeyLinks(unittest.TestCase):
    def links(self):
        html = PAGE.read_text(encoding="utf-8")
        return {text.strip(): href for href, text in re.findall(r'<a [^>]*href="([^"]+)"[^>]*>([^<]+)</a>', html)}

    def test_api_key_link_opens_api_keys_tab(self):
        self.assertEqual(self.links()["Create one on Tinfoil ↗"], "https://dash.tinfoil.sh/?tab=api-keys")

    def test_admin_key_link_opens_admin_keys_tab(self):
        self.assertEqual(self.links()["Create one on Tinfoil (Admin Keys) ↗"], "https://dash.tinfoil.sh/?tab=admin-keys")

    def test_no_link_lands_on_dashboard_overview(self):
        for text, href in self.links().items():
            if "dash.tinfoil.sh" in href:
                self.assertIn("?tab=", href, text)


if __name__ == "__main__":
    unittest.main()
