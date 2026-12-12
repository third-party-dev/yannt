"""Regression tests for shared API identities, content, and destinations."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import assemble
import plain
import split_listings


MODULE = '''from enum import Enum
from typing import overload

class Reader:
    """A reader of records."""
    field: int
    LIMIT = 10

    class Mode(Enum):
        """How to read."""
        FIRST = 1

    @property
    def value(self) -> int:
        """The current value."""
        return 1

    @value.setter
    def value(self, number: int) -> None:
        pass

    def rewind(self):
        """Reset the pointer."""

    @overload
    def read(self, size: int, /) -> bytes: ...

    @overload
    def read(self, *, until: bytes) -> bytes: ...

    def read(self, size=0, *, until=b""):
        """```python
        reader.read(2)
        ```

        Read a record.

        Args:
            size: Number of bytes.
        Returns:
            bytes: The result.
        """

class Child(Reader):
    """A specialized reader."""
    def read(self, size=0, *, until=b""):
        """Read a specialized record."""

class Other:
    """Another reader."""
    def read(self):
        """Read without a size."""
'''


class ApiTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.build = self.root / "build"
        self.project("one")
        (self.root / "guide.md").write_text(
            "# Usage\n\n[Read](api:toolkit.PublicReader.read) and [other](api:toolkit.Other.read).\n")
        path = self.root / "content/example"
        path.mkdir(parents=True)
        (path / "demo.html").write_text(
            '<h2 id="demo">Example</h2><a href="#demo">Jump</a>'
            '<p>Worked example <img src="diagram.svg" alt="Flow"></p>'
            '<p><a href="../../guide.md#usage">Back</a></p>')
        (path / "diagram.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
        (path / "brief.md").write_text("Read exactly one record.\n")
        self.api = {"id": "api", "type": "api", "provider": "python", "root": "one",
                    "modules": ["toolkit"], "source_part": "listing",
                    "attachments": [
                        {"owner": "toolkit.PublicReader", "slot": "tutorial", "part": "guide"},
                        {"owner": "toolkit.PublicReader.read", "slot": "brief", "src": "content/example/brief.md"},
                        {"owner": "toolkit.impl.Reader.read", "slot": "example", "src": "content/example/demo.html"},
                    ]}
        self.manifest = {"title": "Example", "parts": [
            {"id": "guide", "type": "md", "src": "guide.md"},
            self.api, self.listing("listing", "one/toolkit"),
        ]}
        self.addCleanup(assemble.ERRORS.clear)

    def project(self, name):
        package = self.root / name / "toolkit"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text(
            '"""Toolkit utilities."""\nfrom .impl import Reader as PublicReader, Child, Other\n'
            '__all__ = ["PublicReader", "Child", "Other"]\n')
        (package / "impl.py").write_text(MODULE)
        return package / "impl.py"

    def listing(self, name, root):
        generator = Path(__file__).resolve().parents[1] / "generators/listing.py"
        return {"id": name, "type": "generated", "generator": str(generator),
                "args": [root, "--resolver", "python"], "targets": ["web"]}

    def assemble(self, target="web", select=None):
        with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            return assemble.assemble(self.manifest, target, self.root, self.build, select=select,
                                     split=split_listings.split if target == "web" else None)

    def test_public_inventory_and_attachment_round_trip(self):
        self.api["modules"].append("toolkit.impl")
        book = self.assemble()
        self.assertEqual(assemble.ERRORS, [])
        collection = book.collections["api"]
        records = collection.records
        self.assertEqual(records["toolkit.impl.Reader.field"]["kind"], "attribute")
        self.assertEqual(records["toolkit.impl.Reader.Mode.FIRST"]["kind"], "enum-value")
        self.assertEqual(records["toolkit.impl.Reader.LIMIT"]["kind"], "constant")
        self.assertEqual(records["toolkit.impl.Reader.value"]["kind"], "property")
        self.assertEqual(len(records["toolkit.impl.Reader.value"]["signatures"]), 2)
        read = records["toolkit.impl.Reader.read"]
        self.assertEqual(len(read["signatures"]), 3)
        self.assertIn("Read exactly one record.", read["effective_brief"])
        self.assertIn("toolkit.impl.Reader.read", records["toolkit.impl.Child"]["overrides"].values())
        self.assertIn("toolkit.impl.Reader.rewind", records["toolkit.impl.Child"]["inherited"])
        self.assertFalse(any(identity.endswith(".Enum") for identity in records))
        self.assertTrue(any("Reader.field: missing brief" in warning for warning in collection.diagnostics))
        reader = next(p for p in book.parts if p.id == "api-toolkit-impl-reader")
        assemble.retarget(reader.root, book, ".html", reader.id)
        markup = assemble.serialize(reader.root)
        self.assertIn('href="#api-toolkit-impl-reader--member-read"', markup)
        self.assertIn('href="guide.html#guide--usage"', markup)
        self.assertIn('href="guide.html"', markup)
        self.assertIn('href="#api-toolkit-impl-reader--attachment-3-demo"', markup)
        self.assertIn('src="assets/diagram.svg"', markup)
        self.assertIn("reader.read(2)", markup)
        self.assertIn("Read a record.", markup)
        self.assertIn("Number of bytes.", markup)
        self.assertIn("listing-file-impl-py.html#listing--impl-py-L", markup)
        other = next(p for p in book.parts if p.id == "guide")
        self.assertEqual(other.root.xpath("//a/@href"), [
            "#api-toolkit-impl-reader--member-read", "#api-toolkit-impl-other--member-read"])
        listing = next(p for p in book.parts if p.id == "listing-file-impl-py")
        self.assertIn("#api-toolkit-impl-reader--member-read",
                      listing.root.xpath('//a[@class="source-api-link"]/@href'))

    def test_source_paths_are_scoped_and_line_moves_keep_member_anchor(self):
        second = self.project("two")
        self.manifest["parts"].extend([
            {**self.api, "id": "next", "root": "two", "source_part": "listing-two", "attachments": []},
            self.listing("listing-two", "two/toolkit"),
        ])
        self.assemble()
        self.assertEqual(sum("ambiguous API identity" in error for error in assemble.ERRORS), 2)
        assemble.ERRORS.clear()
        (self.root / "guide.md").write_text("# Usage\n\n[Read](api:next:toolkit.PublicReader.read)\n")
        first = self.assemble()
        second.write_text("\n" + MODULE)
        moved = self.assemble()
        self.assertEqual(assemble.ERRORS, [])

        def destination(book, collection):
            part = next(p for p in book.parts if p.id == collection + "-toolkit-impl-reader")
            links = part.root.xpath('.//section[h3[@id=$identity]]//a[@data-source-jump]/@href',
                                    identity=part.id + "--member-read")
            return links[0]

        original = destination(first, "next")
        self.assertTrue(original.startswith("#listing-two--impl-py-L"))
        self.assertEqual(int(destination(moved, "next").rsplit("L", 1)[1]), int(original.rsplit("L", 1)[1]) + 1)
        self.assertEqual(destination(first, "api"), destination(moved, "api"))
        self.assertEqual(first.api_symbols, moved.api_symbols)
        portable = self.assemble("epub")
        reader = next(p for p in portable.parts if p.id == "next-toolkit-impl-reader")
        self.assertIn("toolkit/impl.py:", reader.root.text_content())
        self.assertFalse(reader.root.xpath('.//a[@data-source-jump]'))

    def test_path_validation_and_target_filtering(self):
        for directory in ("one", "two"):
            (self.root / directory).mkdir(exist_ok=True)
            (self.root / directory / "index.md").write_text(f"# {directory}\n")
        self.manifest["parts"].extend([
            {"id": "chapter-one", "type": "md", "src": "one/index.md"},
            {"id": "chapter-two", "type": "md", "src": "two/index.md", "targets": ["epub"]},
        ])
        (self.root / "guide.md").write_text(
            "# Usage\n\n[one](one/index.md#one) [two](two/index.md#two) [missing](@unknown)\n")
        book = self.assemble()
        self.assertEqual(len(assemble.ERRORS), 1)
        self.assertIn("unknown manual part", assemble.ERRORS[0])
        self.assertEqual(book.parts[0].root.xpath('.//a[text()="one"]/@href'), ["#chapter-one--one"])
        self.assertFalse(book.parts[0].root.xpath('.//a[text()="two"]'))

    def test_invalid_contract_and_attachments(self):
        for attachment, diagnostic in [
            ({"owner": "toolkit.Missing", "slot": "example", "src": "bad.html"}, "bad.html: stale attachment"),
            ({"owner": "toolkit.impl.Reader.read", "slot": "brief", "src": "content/example/brief.md"},
             "toolkit.impl.Reader.read: conflicting brief"),
        ]:
            with self.subTest(attachment=attachment):
                self.api["attachments"].append(attachment)
                with self.assertRaisesRegex(ValueError, diagnostic):
                    self.assemble()
                self.api["attachments"].pop()
        (self.root / "content/example/diagram.svg").unlink()
        self.assemble()
        self.assertIn("demo.html (toolkit.impl.Reader.read)", assemble.ERRORS[0])
        self.assertIn("missing asset diagram.svg", assemble.ERRORS[0])
        self.manifest["parts"].append(self.manifest["parts"][0])
        with self.assertRaisesRegex(ValueError, "duplicate part ID"):
            self.assemble()

    def test_json_media_fallback_and_version(self):
        spec = {"id": "media", "type": "api", "provider": "json", "records": "records.json"}
        self.manifest["parts"].append(spec)
        module = {"id": "sample", "name": "sample", "kind": "module",
                  "docstring": "A sample.", "media": [{"src": "diagram.svg", "targets": ["web"]}]}
        data = {"version": 2, "records": [module]}
        path = self.root / "records.json"
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "unsupported API record version"):
            self.assemble()
        data["version"] = 1
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "media requires src, alt and supported targets"):
            self.assemble()
        module["media"][0]["alt"] = "Accessible explanation."
        path.write_text(json.dumps(data))
        book = self.assemble("epub")
        page = next(p for p in book.parts if p.id == "media-sample")
        self.assertIn("Accessible explanation.", page.root.text_content())

    def test_man_group_selector_keeps_member_details(self):
        entry = {"name": "reader", "section": 3, "title": "Read data",
                 "select": [{"heading": "api-toolkit-impl-reader--methods"}]}
        self.manifest["man"] = [entry]
        book = self.assemble("man", plain.selection(self.manifest, "man", entry))
        self.assertEqual(assemble.ERRORS, [])
        root = book.parts[0].root
        self.assertIn("Number of bytes.", root.text_content())
        self.assertNotIn("The current value.", root.text_content())
        self.assertIn("#api-toolkit-impl-reader--member-read", root.xpath(".//a/@href"))


if __name__ == "__main__":
    unittest.main()
