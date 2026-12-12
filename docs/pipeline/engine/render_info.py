"""Render the selected manual as Texinfo and compile it with makeinfo."""

import hashlib
import re
import subprocess
import tempfile
from pathlib import Path

from plain import Format, clean, info_filename


def escape(text):
    return text.replace("@", "@@").replace("{", "@{").replace("}", "@}")


def argument(value):
    return value.replace(",", "@comma{}")


def node_names(parts):
    used = {"Top", "Index"}
    names = {}
    for part in parts:
        title = re.sub(r"[^\w +/-]", " ", part.title).strip() or part.id
        name = title if title not in used else f"{title} - {part.id}"
        names[part.id] = name
        used.add(name)
    return names


class Info(Format):
    escape = staticmethod(escape)

    def __init__(self, names, symbols):
        super().__init__()
        self.names = names
        self.symbols = symbols
        self.written = set(names)
        self.first_heading = True

    def destination(self, identity):
        return self.names.get(identity) or "anchor-" + hashlib.sha256(identity.encode()).hexdigest()[:24]

    def inline_anchor(self, identity):
        if identity and identity not in self.written:
            self.written.add(identity)
            return f"@anchor{{{self.destination(identity)}}}"
        return ""

    def anchor(self, identity):
        if anchor := self.inline_anchor(identity):
            self.emit(anchor)
        for symbol in self.symbols.get(identity, ()):
            self.emit("@findex " + escape(symbol))

    def heading(self, element, value):
        if self.first_heading and element.tag == "h1":
            self.first_heading = False
            return
        self.first_heading = False
        depth = int(element.tag[1])
        command = {1: "section", 2: "section", 3: "subsection", 4: "subsubsection"}.get(depth, "subheading")
        self.emit(f"@{command} {value}")

    def paragraph(self, value):
        if value.strip():
            self.emit("", value.strip(), "")

    def literal(self, value):
        self.emit("", "@example", escape(value).rstrip(), "@end example", "")

    def source_listing(self, rows):
        self.emit("", "@example")
        for identity, value in rows:
            for symbol in self.symbols.get(identity, ()):
                self.emit("@findex " + escape(symbol))
            self.emit(self.inline_anchor(identity) + escape(value))
        self.emit("@end example", "")

    def mark(self, element, value):
        command = {"code": "code", "strong": "strong", "b": "strong", "em": "emph", "i": "emph",
                   "kbd": "kbd", "samp": "samp", "var": "var"}.get(element.tag)
        if command:
            return f"@{command}{{{value}}}"
        if element.tag == "br":
            return "@*\n"
        if element.tag == "a" and (href := element.get("href")):
            if href.startswith("#"):
                dest = argument(escape(self.destination(href[1:])))
                return f"@ref{{{dest},,{argument(value)}}}"
            return f"@uref{{{argument(escape(href))},{argument(value)}}}"
        return value

    def list_block(self, element):
        ordered = element.tag == "ol"
        command = "enumerate" if ordered else "itemize"
        self.emit("", f"@{command} " + (element.get("start", "1") if ordered else "@bullet"))
        for item in element:
            if item.tag != "li":
                continue
            self.anchor(item.get("id"))
            lead, remainder = self.contents(item)
            self.emit(f"@item {lead}" if lead else "@item")
            for child in remainder:
                self.walk(child)
        self.emit(f"@end {command}", "")

    def definitions(self, element):
        self.emit("", "@table @asis")
        for child in element:
            self.anchor(child.get("id"))
            if child.tag == "dt":
                self.emit("@item " + self.inline(child))
            elif child.tag == "dd":
                lead, remainder = self.contents(child)
                if lead:
                    self.emit(lead)
                for item in remainder:
                    self.walk(item)
        self.emit("@end table", "")

    def table(self, element):
        rows = [[cell for cell in row if cell.tag in {"td", "th"}] for row in element.xpath(".//tr")]
        if not rows or not rows[0]:
            return
        width = len(rows[0])
        if any(len(row) != width for row in rows):
            self.literal("\n".join(" | ".join(cell.text_content() for cell in row) for row in rows))
            return
        fractions = " ".join([f"{1 / width:.6f}"] * width)
        self.emit("", "@multitable @columnfractions " + fractions)
        for row in rows:
            marker = "@headitem" if all(cell.tag == "th" for cell in row) else "@item"
            self.emit(marker + " " + " @tab ".join(self.inline(cell).strip().replace("\n", " ") for cell in row))
        self.emit("@end multitable", "")

    def quotation(self, element):
        self.emit("", "@quotation")
        for child in element:
            self.walk(child)
        self.emit("@end quotation", "")


def render(book, out, entry):
    if not book.parts:
        raise ValueError(f"{entry['name']}: Info selection is empty")
    names = node_names(book.parts)
    symbols = {}
    for name, anchors in book.symbols.items():
        for anchor in anchors:
            if anchor in book.idmap:
                symbols.setdefault(anchor, []).append(name)
    for collection in book.collections.values():
        for identity in collection.records:
            pid, anchor = collection.destinations[identity]
            destination = f"{pid}--{anchor}" if anchor else pid
            if destination in book.idmap:
                symbols.setdefault(destination, []).append(identity)
    formatter = Info(names, symbols)
    title = escape(entry.get("title", book.meta["title"]))
    formatter.emit(r"\input texinfo", f"@setfilename {entry['out']}", f"@settitle {title}")
    if category := entry.get("dir_category"):
        formatter.emit(f"@dircategory {escape(category)}")
    if directory_text := entry.get("dir_entry"):
        formatter.emit("@direntry", "* " + escape(directory_text).lstrip("* "), "@end direntry")
    formatter.emit("", "@node Top", f"@top {title}", "", "@menu",
                   *(f"* {escape(name)}::" for name in names.values()))
    if symbols:
        formatter.emit("* Index::")
    formatter.emit("@end menu", "")
    for part in book.parts:
        formatter.first_heading = True
        formatter.emit(f"@node {escape(names[part.id])}", f"@chapter {escape(part.title)}")
        formatter.walk(clean(part.root))
        formatter.emit("")
    if symbols:
        formatter.emit("@node Index", "@unnumbered Index", "@printindex fn", "")
    formatter.emit("@bye", "")
    directory = out / "info"
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as work:
        path = Path(work) / info_filename(entry)
        path.write_text("\n".join(formatter.lines), encoding="utf-8")
        result = subprocess.run(["makeinfo", "--no-split", "--error-limit=1", "-o", entry["out"], path.name],
                                cwd=work, text=True, capture_output=True)
        if result.returncode or result.stderr.strip():
            raise ValueError(f"{entry['name']}: {result.stderr or result.stdout}".rstrip())
        path.replace(directory / path.name)
        (Path(work) / entry["out"]).replace(directory / entry["out"])
    print("info ->", directory / entry["out"])
