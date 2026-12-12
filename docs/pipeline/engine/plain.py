"""Select and simplify assembled content for POSIX formats."""

import re
from copy import deepcopy
from pathlib import Path

from assemble import HEAD, has_class

INLINE = {"a", "b", "br", "code", "em", "i", "kbd", "samp", "span", "strong", "var"}


def output_entries(manifest, target):
    entries = manifest.get(target, [])
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"the manifest requires at least one {target} output")
    outputs = set()
    for entry in entries:
        name = entry.get("name", "")
        section = str(entry.get("section", ""))
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]*", name):
            raise ValueError(f"invalid {target} output name {name!r}")
        if target == "man" and not re.fullmatch(r"[1-9][a-zA-Z0-9]*", section):
            raise ValueError(f"{name}: invalid man section {section!r}")
        default = name + "." + (section if target == "man" else "info")
        filename = entry.get("out", default)
        if filename in outputs or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]*", filename):
            raise ValueError(f"invalid or duplicate output filename {filename!r}")
        outputs.add(filename)
        yield {**entry, "out": filename}


def selection(manifest, target, entry):
    return Selection(target, entry, list(output_entries(manifest, "man")) if target == "man" else [])


class Selection:
    def __init__(self, target, entry, man_pages):
        self.target = target
        self.entry = entry
        self.selectors = []
        for page in man_pages:
            selectors = page.get("select")
            if not isinstance(selectors, list) or not selectors:
                raise ValueError(f"{page['name']}: select requires at least one part or heading")
            for selector in selectors:
                if (not isinstance(selector, dict) or len(selector) != 1
                        or not (selector.get("part") or selector.get("heading"))):
                    raise ValueError(f"{page['name']}: invalid selector {selector!r}")
            self.selectors.extend(selectors)
        if target == "info":
            include = entry.get("include", "all")
            excludes = entry.get("exclude_parts", [])
            if include != "all" and not isinstance(include, list):
                raise ValueError("Info include must be 'all' or a list of part IDs")
            if not isinstance(excludes, list):
                raise ValueError("Info exclude_parts must be a list of part IDs")

    def includes(self, spec):
        pid = spec["id"]
        if self.target == "man":
            return any(item.get("part") == pid or item.get("heading", "").startswith(pid + "--")
                       for item in self.selectors)
        include = self.entry.get("include", "all")
        if pid in self.entry.get("exclude_parts", ()):
            return False
        if include != "all":
            return pid in include
        return spec["type"] != "generated" or "info" in (spec.get("targets") or ())

    def prune(self, book):
        if self.target == "info":
            include = self.entry.get("include", "all")
            excludes = self.entry.get("exclude_parts", [])
            requested = excludes if include == "all" else include + excludes
            for pid in requested:
                if pid not in book.known:
                    raise ValueError(f"unknown Info part {pid!r}")
            return
        validate_selectors(book.parts, self.selectors)
        for part in book.parts:
            part.root = project(part, self.selectors)


def validate_selectors(parts, selectors):
    part_ids = {part.id for part in parts}
    headings = {element.get("id") for part in parts for element in part.root.iter(*HEAD)}
    for selector in selectors:
        if selector.get("part") in part_ids or selector.get("heading") in headings:
            continue
        raise ValueError(f"unavailable man selection {selector!r}")


def project(part, selectors):
    """Copy the union of a part's selected heading ranges, keeping ancestor containers."""
    root = deepcopy(part.root)
    if {"part": part.id} in selectors:
        return root
    selected = {selector.get("heading") for selector in selectors if "heading" in selector}
    keep = {root}
    found = False
    for h in root.iter(*HEAD):
        if h.get("id") not in selected:
            continue
        found = True
        keep.update(h.iterancestors())
        keep.update(h.iter())
        for detail in root.xpath('.//*[@data-api-details-for=$heading]', heading=h.get("id")):
            keep.update(detail.iterancestors())
            keep.update(detail.iter())
        for element in h.itersiblings():
            if element.tag in HEAD and element.tag <= h.tag:
                break
            keep.update(element.iter())
    if not found:
        return None
    for element in list(root.iterdescendants()):
        if element not in keep and element.getparent() in keep:
            element.getparent().remove(element)
    return root


def man_fragments(book, entry):
    fragments = []
    for selector in entry["select"]:
        for part in book.parts:
            if (root := project(part, [selector])) is not None:
                fragments.append((part, root))
    return fragments


def clean(root):
    for element in list(root.iter()):
        if element.getparent() is None or not isinstance(element.tag, str):
            continue
        if (element.tag in {"script", "style", "nav"} or has_class(element, "secnum")
                or has_class(element, "source-api-link")
                or has_class(element, "toc-list")):
            element.drop_tree()
        elif element.tag in {"img", "svg"}:
            label = element.get("alt") or element.get("aria-label") or ""
            element.text = f"[{label}]" if label else ""
            del element[:]
            element.tag = "span"
    return root


def info_filename(entry):
    return Path(entry["out"]).with_suffix(".texi").name


class Format:
    """Walk the common block structure and delegate output syntax."""

    def __init__(self):
        self.lines = []

    def emit(self, *lines):
        self.lines.extend(lines)

    def inline(self, element):
        value = self.escape(element.text or "")
        for child in element:
            if isinstance(child.tag, str):
                content = self.inline(child)
                value += self.inline_anchor(child.get("id")) + self.mark(child, content)
            value += self.escape(child.tail or "")
        return value

    def walk(self, element):
        tag = element.tag
        if not isinstance(tag, str):
            return
        self.anchor(element.get("id"))
        if tag in HEAD:
            self.heading(element, self.inline(element))
        elif tag == "div" and has_class(element, "code"):
            rows = [(row.find('span[@class="n"]').get("id"), row.find('span[@class="c"]').text_content())
                    for row in element.findall('div[@class="l"]')]
            self.source_listing([(identity, value.removesuffix("\u200b")) for identity, value in rows])
        elif tag == "pre":
            if has_class(element, "api-signature"):
                self.signature(element.text_content())
            else:
                self.literal(element.text_content())
        elif tag in {"p", "figcaption"}:
            value = self.inline(element)
            if any(has_class(element, heading) for heading in HEAD):
                value = self.mark(element.makeelement("strong"), value)
            self.paragraph(value)
        elif tag in INLINE:
            self.paragraph(self.mark(element, self.inline(element)))
        elif tag in {"ul", "ol"}:
            self.list_block(element)
        elif tag == "dl":
            self.definitions(element)
        elif tag == "table":
            self.table(element)
        elif tag == "hr":
            self.paragraph("")
        elif tag in {"blockquote", "aside"}:
            self.quotation(element)
        else:
            if element.text and element.text.strip():
                self.paragraph(self.escape(element.text))
            for child in element:
                self.walk(child)
                if child.tail and child.tail.strip():
                    self.paragraph(self.escape(child.tail))

    def contents(self, element):
        text = element.text or ""
        lead = self.escape(text)
        remainder = []
        for child in element:
            if child.tag in {"p", "ul", "ol", "pre", "dl", "blockquote", "table", "div"}:
                remainder.append(child)
            elif isinstance(child.tag, str):
                lead += self.inline_anchor(child.get("id")) + self.mark(child, self.inline(child))
            lead += self.escape(child.tail or "")
        return lead.strip(), remainder

    def source_listing(self, rows):
        self.literal("\n".join(value for _, value in rows))

    def inline_anchor(self, identity):
        return ""

    def signature(self, value):
        self.literal(value)

    def anchor(self, identity):
        pass
