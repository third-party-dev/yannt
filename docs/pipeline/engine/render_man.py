"""Render selected manual content in the portable man macro language."""

import re
import subprocess
import textwrap
from datetime import date

from plain import Format, clean, man_fragments, output_entries


def escape(text, *, hyphens=True):
    escaped = text.replace("\\", r"\e")
    if hyphens:
        escaped = escaped.replace("-", r"\-")
    return re.sub(r"(?m)^([.'])", r"\\&\1", escaped)


def flow(text):
    lines = []
    for line in text.splitlines():
        if line == ".br":
            lines.append(line)
        else:
            for wrapped in textwrap.wrap(line, width=76, break_long_words=False, break_on_hyphens=False):
                lines.append(r"\&" + wrapped if wrapped.startswith((".", "'")) else wrapped)
    return lines


class Man(Format):
    escape = staticmethod(escape)

    def __init__(self, current, destinations):
        super().__init__()
        self.current = current
        self.destinations = destinations
        self.references = set()
        self.heading_base = 1

    def paragraph(self, value):
        if value.strip():
            if not self.lines[-1].startswith((".SH ", ".SS ")):
                self.emit(".PP")
            self.emit(*flow(value.strip()))

    def heading(self, element, value):
        depth = int(element.tag[1]) - self.heading_base
        quote = value.replace('"', r'\(dq')
        if depth <= 1:
            macro = ".SH" if depth <= 0 else ".SS"
            self.emit(f'{macro} "{quote}"')
        else:
            self.paragraph(r"\fB" + value + r"\fP")

    def literal(self, value):
        self.emit(".RS", ".nf", escape(value).rstrip(), ".fi", ".RE")

    def signature(self, value):
        self.paragraph(r"\fB" + escape(value) + r"\fP")

    def mark(self, element, value):
        tag = element.tag
        if tag in {"code", "strong", "b", "kbd", "samp"}:
            return r"\fB" + value + r"\fP"
        if tag in {"em", "i", "var"}:
            return r"\fI" + value + r"\fP"
        if tag == "br":
            return "\n.br\n"
        if tag == "a" and (href := element.get("href")):
            if href.startswith("#"):
                targets = self.destinations.get(href[1:], ())
                if self.current not in targets and targets:
                    reference = targets[0]
                    self.references.add(reference)
                    return f"{value} ({escape(reference)})"
            else:
                return f"{value} <{escape(href)}>"
        return value

    def list_block(self, element):
        for number, item in enumerate(element, int(element.get("start", "1"))):
            if item.tag != "li":
                continue
            mark = f"{number}." if element.tag == "ol" else r"\(bu"
            lead, remainder = self.contents(item)
            if not lead and remainder and remainder[0].tag == "p":
                lead = self.inline(remainder.pop(0))
            self.emit(f'.IP "{mark}" 4', *flow(lead))
            for child in remainder:
                self.walk(child)

    def definitions(self, element):
        for child in element:
            if child.tag == "dt":
                self.emit(".TP", self.inline(child))
            elif child.tag == "dd":
                lead, remainder = self.contents(child)
                if not lead and remainder and remainder[0].tag == "p":
                    lead = self.inline(remainder.pop(0))
                if lead:
                    self.emit(*flow(lead))
                for item in remainder:
                    self.walk(item)

    def table(self, element):
        rows = [[self.inline(cell).strip().replace("\n", " ") for cell in row if cell.tag in {"td", "th"}]
                for row in element.xpath(".//tr")]
        if rows and rows[0] and all(len(row) == len(rows[0]) for row in rows):
            self.emit(".TS", "tab(|);", " ".join(["l"] * len(rows[0])) + ".")
            self.emit(*(r"\&" + "|".join(value.replace("|", r"\N'124'") for value in row) for row in rows))
            self.emit(".TE")
        elif rows:
            self.emit(".nf", *("  ".join(row) for row in rows), ".fi")

    def quotation(self, element):
        self.emit(".RS")
        for child in element:
            self.walk(child)
        self.emit(".RE")


def render(book, out, entry):
    directory = out / "man"
    directory.mkdir(parents=True, exist_ok=True)
    page_name = lambda spec: f"{spec['name']}({spec['section']})"
    destinations = {}
    for spec in output_entries(book.meta, "man"):
        for part, root in man_fragments(book, spec):
            for element in root.iter():
                if identity := element.get("id"):
                    destinations.setdefault(identity, []).append(page_name(spec))
    formatter = Man(page_name(entry), destinations)
    name = entry["name"]
    page_date = entry.get("date", "auto")
    if page_date == "auto":
        page_date = date.today().isoformat()
    metadata = [name.upper(), entry["section"], page_date, entry.get("source", ""), book.meta["title"]]
    header = [escape(str(value), hyphens=index != 2).replace('"', r'\(dq')
              for index, value in enumerate(metadata)]
    formatter.emit(".TH " + " ".join(f'"{value}"' for value in header),
                   ".SH NAME", escape(name) + r" \- " + escape(entry["title"]))
    for part, root in man_fragments(book, entry):
        clean(root)
        headings = [int(h.tag[1]) for h in root.iter() if isinstance(h.tag, str) and re.fullmatch("h[1-6]", h.tag)]
        formatter.heading_base = min(headings, default=1)
        formatter.walk(root)
    seen = set(entry.get("see_also", [])) | formatter.references
    if seen:
        formatter.emit(".SH SEE ALSO")
        for index, reference in enumerate(sorted(seen)):
            suffix = "," if index < len(seen) - 1 else ""
            match = re.fullmatch(r"(.+)\(([^()]+)\)", reference)
            if match:
                formatter.emit(f'.BR "{escape(match[1])}" "({escape(match[2])}){suffix}"')
            else:
                formatter.emit(escape(reference) + suffix)
    path = directory / entry["out"]
    lint = subprocess.run(["mandoc", "-Tlint", "-W", "warning"], input="\n".join(formatter.lines) + "\n",
                          text=True, capture_output=True)
    if lint.returncode:
        raise ValueError(f"{path}: {lint.stdout}{lint.stderr}".rstrip())
    path.write_text("\n".join(formatter.lines) + "\n", encoding="utf-8")
    print("man  ->", path)
