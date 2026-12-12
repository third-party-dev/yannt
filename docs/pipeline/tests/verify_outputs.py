"""Inspect a built sample or pilot, including PDF annotations and EPUB destinations."""

import argparse
import shutil
import subprocess
from pathlib import Path
from zipfile import ZipFile

from lxml import html
from pypdf import PdfReader


def check_pdf(path, source, destination, bookmark):
    book = PdfReader(path)
    start = book.get_destination_page_number(book.named_destinations[source])
    end = book.get_destination_page_number(book.named_destinations[destination])
    assert start != end, (source, destination)
    annotations = [ref.get_object() for page in book.pages[start:end] for ref in page.get("/Annots", ())]
    assert any(item.get("/Dest") == destination for item in annotations), destination

    def bookmarks(items):
        for item in items:
            if isinstance(item, list):
                yield from bookmarks(item)
            else:
                yield item.title

    assert any(title == bookmark or title.endswith(" " + bookmark)
               for title in bookmarks(book.outline)), bookmark
    return start + 1, end + 1


def check_epub(path, source, destination, anchor):
    with ZipFile(path) as book:
        chapter = html.fromstring(book.read(f"OEBPS/{source}.xhtml"))
        assert f"{destination}.xhtml#{anchor}" in chapter.xpath("//a/@href")
        target = html.fromstring(book.read(f"OEBPS/{destination}.xhtml"))
        assert len(target.xpath('//*[@id=$anchor]', anchor=anchor)) == 1
        return book.namelist()


def check_sample(out):
    assert (out / "web/assets/diagram.svg").is_file()
    assert not (out / "web/epub-notes.html").exists()
    listing = html.parse(out / "web/listing.html")
    assert listing.xpath('//main//h1[@id="listing--source-listing"]/text()') == ["Sample Toolkit Source"]
    assert listing.xpath('//main//a[text()="sample guide"]/@href') == ["guide.html"]
    sidebar = listing.xpath('//nav[@class="side"]')[0]
    assert len(sidebar.xpath('./ol/li[contains(concat(" ", @class, " "), " sidebar-part ")]')) == 6
    primary = sidebar.xpath('.//details[summary="Sample Toolkit Source" and @open]')[0]
    assert primary.xpath('./ul/li/a[text()="Overview" and @aria-current="page"]/@href') == ["listing.html"]
    assert primary.xpath('.//a[@href="listing-file-walker-py.html"]')
    secondary = sidebar.xpath('.//details[ul/li/a[@href="anotherlisting.html" and text()="Overview"]]')[0]
    assert secondary.xpath('.//a[text()="Overview"]/@href') == ["anotherlisting.html"]
    assert not secondary.xpath('.//a[@href="listing-file-walker-py.html"]')
    guide = (out / "web/guide.html").read_text()
    assert "only appears on the" in guide
    assert "only appears in the" not in guide
    src, dest = check_pdf(out / "book.pdf", "guide", "reference--options", "Options")
    pdf = PdfReader(out / "book.pdf")
    assert "epub-notes" not in pdf.named_destinations
    pages = " ".join(page.extract_text() for page in pdf.pages)
    assert "only appears in the PDF" in " ".join(pages.split())
    archive = check_epub(out / "book.epub", "guide", "reference", "reference--options")
    assert {"OEBPS/assets/diagram.svg", "OEBPS/epub-notes.xhtml"}.issubset(archive)
    return src, dest


def check_pilot(out):
    page = "api-thirdparty-pparse-lib-node-node"
    anchor = page + "--member-load"
    web = out / "web"
    guide = html.parse(web / "node-guide.html")
    assert f"{page}.html#{anchor}" in guide.xpath("//main//a/@href")
    pages = {path.name: html.parse(path) for path in web.glob("api*.html")}
    for name, content in pages.items():
        for href in content.xpath('//ul[@class="api-summary"]/li/a/@href'):
            filename, _, fragment = href.partition("#")
            destination = pages[filename or name]
            assert not fragment or len(destination.xpath('//*[@id=$id]', id=fragment)) == 1, (name, href)
    node = pages[f"{page}.html"]
    assert len(node.xpath('//*[@id=$anchor]', anchor=anchor)) == 1
    assert node.xpath('//nav[@aria-label="On this page"]//a[@href=$href]', href=f"#{page}--methods")
    detail = node.xpath('//section[h3/@id=$anchor]', anchor=anchor)[0]
    filename, line = detail.xpath('.//a[@data-source-jump]/@href')[0].split("#", 1)
    listing = html.parse(web / filename)
    assert listing.xpath('//*[@id=$line]/../a[@href=$href]', line=line, href=f"{page}.html#{anchor}")
    assert "node-guide.html#node-guide--loading-a-pparse-node" in detail.xpath(".//a/@href")
    src, dest = check_pdf(out / "book.pdf", "node-guide", anchor, "thirdparty.pparse.lib.node.Node")
    archive = check_epub(out / "book.epub", "node-guide", page, anchor)
    assert "OEBPS/listing.xhtml" not in archive
    with ZipFile(out / "book.epub") as book:
        chapter = html.fromstring(book.read(f"OEBPS/{page}.xhtml"))
        detail = chapter.xpath('//section[h3/@id=$anchor]', anchor=anchor)[0]
        assert "thirdparty/pparse/lib/node.py:" in detail.text_content()
        assert not detail.xpath('.//a[@data-source-jump]')
    return src, dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--epubcheck", default="epubcheck")
    args = parser.parse_args()
    pages = (check_pilot if args.pilot else check_sample)(args.out)
    epubcheck = shutil.which(args.epubcheck)
    if not epubcheck:
        parser.error(f"EPUBCheck executable not found: {args.epubcheck}")
    launcher = Path(epubcheck).resolve()
    command = ["java", "-jar", launcher] if launcher.suffix == ".jar" else [epubcheck]
    subprocess.run([*command, args.out / "book.epub"], check=True)
    print(f"Verified the PDF link from page {pages[0]} to {pages[1]} and its EPUB equivalent.")


if __name__ == "__main__":
    main()
