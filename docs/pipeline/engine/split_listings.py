"""Split generated source-file sections into pages for browser outputs."""

import lxml.html as LH
from lxml.etree import SubElement
from copy import deepcopy

from assemble import Part, err


def split(book):
    parts = []
    used = {part.id for part in book.parts}
    for part in book.parts:
        parts.append(part)
        files = part.root.xpath('./section[@data-source-file]')
        if part.kind != "generated" or not files:
            continue
        index = LH.Element("ul")
        part.root.insert(part.root.index(files[0]), index)
        for section in files:
            heading = section.find("h2")
            if heading is None or not heading.get("id"):
                err(f"[{part.id}] source file has no anchored heading")
                continue
            anchor = heading.get("id")
            page_id = anchor.replace("--", "-", 1)
            if page_id in used:
                err(f"[{part.id}] source page ID collision: {page_id}")
                continue
            used.add(page_id)
            page = Part({"id": page_id, "type": "generated", "numbered": False})
            page.title = section.get("data-source-file")
            page.spec["source_path"] = page.title
            page.spec["source_index"] = part.id
            page.root = LH.Element("section", {"class": "part", "id": page_id})
            for style in part.root.xpath('./style[@data-source-style]'):
                page.root.append(deepcopy(style))
            back = SubElement(page.root, "p")
            link = SubElement(back, "a", href="#" + part.id)
            link.text = "Source listing index"
            page.root.append(section)
            item = SubElement(index, "li")
            link = SubElement(item, "a", href="#" + anchor)
            link.text = page.title
            for element in page.root.iter():
                if element.get("id"):
                    book.idmap[element.get("id")] = page_id
            parts.append(page)
    book.parts = parts
    for heading in book.outline:
        heading["part"] = book.idmap[heading["id"]]
