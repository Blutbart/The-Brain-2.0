import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "thebrain" / "web"


def strip_comments(text: str, suffix: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    if suffix == ".html":
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    if suffix == ".js":
        text = re.sub(r"(^|[^:\\])//[^\n]*", r"\1", text)
    return text


class WebAssetTests(unittest.TestCase):
    def test_index_references_existing_files(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'(?:src|href)="([^"#][^"]*)"', html)
        self.assertIn("/static/app.js", refs)
        self.assertIn("/static/app.css", refs)
        for ref in refs:
            self.assertTrue(ref.startswith("/static/"), ref)
            self.assertTrue((WEB / ref[len("/static/"):]).is_file(), ref)

    def test_no_external_urls_in_web(self):
        for p in WEB.iterdir():
            text = strip_comments(p.read_text(encoding="utf-8"), p.suffix)
            self.assertNotRegex(text, r"https?://", p.name)
            self.assertNotIn("@import", text, p.name)

    def test_no_inline_script_or_style(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for tag in re.findall(r"<script\b[^>]*>", html):
            self.assertIn("src=", tag)
        self.assertNotRegex(html, r"<script\b[^>]*>\s*[^<\s]")
        self.assertNotIn("<style", html)
        for p in WEB.iterdir():
            text = p.read_text(encoding="utf-8")
            self.assertNotIn("style=", text, p.name)
            self.assertNotRegex(text, r"\bon[a-z]+=\"", p.name)
        js = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("eval(", js)
        self.assertNotIn("confirm(", js)
        self.assertNotIn("localStorage", js)

    def test_shell_api_exposed(self):
        js = (WEB / "app.js").read_text(encoding="utf-8")
        for name in ("openSearch", "folderPicked", "reindex", "windowFocused"):
            self.assertIn(name, js)


if __name__ == "__main__":
    unittest.main()
