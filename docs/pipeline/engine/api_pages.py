"""Normalize versioned API collections into ordinary manual parts."""

import json
import re
from collections import defaultdict
from pathlib import Path

from lxml import etree
import lxml.html as LH

from assemble import HEAD, TARGET_ONLY, _MD, fragment, slugify


VERSION = 1
GROUPS = {
    "class": "Nested types", "type alias": "Type aliases", "property": "Properties",
    "method": "Methods", "function": "Functions", "constant": "Constants",
    "enum-value": "Enum values", "attribute": "Attributes",
}
SLOTS = ("brief", "explanation", "example", "tutorial")


def node(parent, tag, text=None, **attrs):
    element = etree.SubElement(parent, tag, attrib=attrs)
    element.text = text
    return element


def append_fragment(parent, html, prefix):
    div = fragment(html)
    ids = {element.get("id") for element in div.iter() if element.get("id")}
    for element in div.iter():
        if identity := element.get("id"):
            element.set("id", prefix + identity)
        if element.tag in HEAD:
            element.tag = "h5"
            element.set("class", (element.get("class", "") + " toc-skip").strip())
        href = element.get("href", "")
        if href.startswith("#") and href[1:] in ids:
            element.set("href", "#" + prefix + href[1:])
    if div.text and div.text.strip():
        node(parent, "p", div.text)
    parent.extend(list(div))


def prose(markdown):
    tokens = _MD.parse(markdown)
    for before, inline in zip(tokens, tokens[1:]):
        if before.type == "paragraph_open" and before.level == 0 and inline.type == "inline":
            return " ".join(fragment(_MD.renderInline(inline.content)).text_content().split())
    return ""


def dotted_name(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[\w]+(?:\.[\w]+)*", value))


def load_records(spec, root):
    provider = spec.get("provider")
    if provider == "python":
        from python_api import extract
        modules = spec.get("modules")
        if (not isinstance(modules, list) or not modules or
                any(not dotted_name(module) for module in modules) or len(set(modules)) != len(modules)):
            raise ValueError("modules must be a nonempty list of distinct module names")
        if not root.is_dir():
            raise ValueError(f"source root does not exist: {root}")
        return extract(root, modules)
    if provider == "json":
        return json.loads((root / spec["records"]).read_text(encoding="utf-8"))
    raise ValueError(f"unknown API provider {provider!r}")


class Collection:
    def __init__(self, spec, manifest_root, manual_parts):
        self.spec, self.id = spec, spec["id"]
        self.root = (manifest_root / spec.get("root", ".")).resolve()
        self.source_part = spec.get("source_part")
        if spec.get("provider") == "python" and "root" not in spec:
            raise ValueError("the Python provider requires a source root")
        if self.source_part and manual_parts.get(self.source_part, {}).get("type") != "generated":
            raise ValueError(f"unknown generated source_part {self.source_part!r}")
        data = load_records(spec, self.root if spec.get("provider") == "python" else manifest_root)
        if data.get("version") != VERSION:
            raise ValueError(f"unsupported API record version {data.get('version')!r}")
        self.records = {}
        for record in data["records"]:
            identity = record["id"]
            if not dotted_name(identity) or identity in self.records:
                raise ValueError(f"invalid or duplicate API identity {identity!r}")
            if not dotted_name(record["name"]) or not isinstance(record["kind"], str):
                raise ValueError(f"{identity}: invalid name or declaration kind")
            if source := record.get("source"):
                path = Path(source["path"])
                line = source["line"]
                if path.is_absolute() or ".." in path.parts or type(line) is not int or line < 1:
                    raise ValueError(f"{identity}: invalid root-relative source span")
                if type(source.get("end_line", line)) is not int or source.get("end_line", line) < line:
                    raise ValueError(f"{identity}: source end line precedes its start")
            self.records[identity] = record
        self.aliases = dict(data.get("aliases", {}))
        for alias, target in self.aliases.items():
            if not dotted_name(alias) or target not in self.records or (alias in self.records and alias != target):
                raise ValueError(f"invalid alias {alias!r} for {target!r}")
        self.diagnostics = list(data.get("diagnostics", ()))
        self.members = defaultdict(list)
        self.destinations = {}
        self.attachments = defaultdict(lambda: defaultdict(list))
        for identity, record in self.records.items():
            kind = record["kind"]
            owner = record.get("owner")
            if kind != "module" and (owner not in self.records or self.records[owner]["kind"] not in {"module", "class"}):
                raise ValueError(f"{identity}: invalid owner {owner!r}")
            if kind != "module":
                self.members[owner].append(record)
            if kind in ("module", "class"):
                self.destinations[identity] = (self.id + "-" + slugify(identity.replace("_", "-")), "")
            self.validate_media(record)
        if not self.records or not any(record["kind"] == "module" for record in self.records.values()):
            raise ValueError("an API collection requires a module record")
        seen = set(self.destinations.values())
        if len(seen) != len(self.destinations):
            raise ValueError("colliding module or class page IDs")
        for identity, record in self.records.items():
            if identity not in self.destinations:
                dest = (self.destinations[record["owner"]][0], "member-" + record["name"])
                if dest in seen:
                    raise ValueError(f"{identity}: duplicate member anchor {dest[1]!r}")
                seen.add(dest)
                self.destinations[identity] = dest
        for alias, identity in self.aliases.items():
            self.destinations[alias] = self.destinations[identity]
        for index, attachment in enumerate(spec.get("attachments", ()), 1):
            self.bind(attachment, index, manifest_root, manual_parts)
        for identity, record in self.records.items():
            authored = self.attachments[identity]["brief"]
            body = record.get("body") or [{"markdown": record.get("docstring", "")}]
            record["body"] = body
            record["effective_brief"] = (
                authored[0]["brief"] if authored else record.get("brief") or
                next((brief for item in body if not item.get("title")
                      if (brief := prose(item.get("markdown", "")))), "")
            )
            if not record["effective_brief"]:
                source = record.get("source")
                where = f"{source['path']}:{source['line']}: " if source else ""
                self.diagnostics.append(f"{where}{identity}: missing brief")

    @staticmethod
    def validate_media(record):
        for media in record.get("media", ()):
            targets = media.get("targets")
            if (not media.get("src") or not media.get("alt", "").strip() or
                    not isinstance(targets, list) or not targets or any(target not in TARGET_ONLY for target in targets)):
                raise ValueError(f"{record['id']}: media requires src, alt and supported targets")

    def bind(self, attachment, index, root, manual_parts):
        name = attachment.get("owner")
        owner = self.aliases.get(name, name)
        slot = attachment.get("slot")
        location = attachment.get("src") or f"attachment {index}"
        if owner not in self.records:
            raise ValueError(f"{location}: stale attachment owner {name!r}")
        if slot not in SLOTS or bool(attachment.get("part")) == bool(attachment.get("src")):
            raise ValueError(f"{location}: {name}: choose a valid slot and either src or part")
        bound = dict(attachment)
        if target := bound.get("part"):
            if slot != "tutorial" or target not in manual_parts:
                raise ValueError(f"{location}: {name}: invalid tutorial part {target!r}")
        else:
            path = root / bound["src"]
            try:
                raw = path.read_text(encoding="utf-8")
            except OSError as exc:
                raise ValueError(f"{location}: {name}: {exc}") from exc
            if path.suffix.lower() not in (".md", ".html"):
                raise ValueError(f"{location}: {name}: expected a Markdown or HTML attachment")
            bound["html"] = _MD.render(raw) if path.suffix.lower() == ".md" else raw
            if slot == "brief":
                if self.attachments[owner][slot]:
                    raise ValueError(f"{location}: {name}: conflicting brief overrides")
                bound["brief"] = " ".join(fragment(bound["html"]).text_content().split())
                if not bound["brief"]:
                    raise ValueError(f"{location}: {name}: empty brief override")
            bound.update(origin=str(path), prefix=f"attachment-{index}-", owner=name)
        self.attachments[owner][slot].append(bound)

    def page(self, page_id, title, parent=None):
        spec = {"id": page_id, "title": title, "type": "api-page", "numbered": False,
                "targets": self.spec.get("targets"), "api_parent": parent}
        section = LH.Element("section", {"class": "part api-reference", "id": page_id, "data-part": page_id})
        node(section, "h1", title, id="overview")
        return spec, section

    def reference(self, parent, identity, label):
        if identity in self.destinations:
            return node(parent, "a", label, href=f"api:{self.id}:{identity}")
        return node(parent, "code", label)

    def render_attachments(self, parent, record, slots):
        for slot in slots:
            for attachment in self.attachments[record["id"]][slot]:
                if target := attachment.get("part"):
                    self.reference_part(parent, target, attachment)
                    continue
                wrapper = node(parent, "div", **{"class": "api-attachment", "data-origin": attachment["origin"],
                                                "data-attachment-owner": attachment["owner"]})
                if slot in ("example", "tutorial"):
                    node(wrapper, "p", attachment.get("title", slot.capitalize()), **{"class": "api-label"})
                append_fragment(wrapper, attachment["html"], attachment["prefix"])

    def reference_part(self, parent, target, attachment):
        p = node(parent, "p")
        node(p, "a", attachment.get("title", "Tutorial"), href="@" + target,
             **{"data-part-title": target if "title" not in attachment else ""})

    def introduction(self, parent, record, *, is_page=False):
        identity = record["id"]
        if is_page and self.attachments[identity]["brief"]:
            self.render_attachments(parent, record, ("brief",))
        elif is_page and record["effective_brief"]:
            node(parent, "p", record["effective_brief"], **{"class": "api-brief"})
        for signature in record.get("signatures", []):
            node(node(parent, "pre", **{"class": "api-signature"}), "code", signature)
        bases = record.get("bases", [])
        if bases:
            p = node(parent, "p", "Bases: ")
            for index, base in enumerate(bases):
                link = self.reference(p, base["id"], base["name"])
                if index < len(bases) - 1:
                    link.tail = ", "
        owner = self.records.get(record.get("owner"), {})
        if original := owner.get("overrides", {}).get(record["name"]):
            self.reference(node(parent, "p", "Overrides "), original, original)
        if is_page:
            self.render_attachments(parent, record, ("tutorial",))

    def detail(self, parent, record, target, *, is_page=False):
        identity = record["id"]
        if not is_page:
            self.introduction(parent, record)
        for index, block in enumerate(record["body"], 1):
            prefix = f"doc-{identity}-{index}-"
            if title := block.get("title"):
                node(parent, "p", title, **{"class": "api-label"})
            if items := block.get("items"):
                dl = node(parent, "dl")
                for item_index, item in enumerate(items, 1):
                    item_prefix = f"{prefix}{item_index}-"
                    label = item["name"]
                    if item.get("type"):
                        label += (": " if label else "") + item["type"]
                    if item.get("default"):
                        label += " = " + item["default"]
                    if label:
                        node(node(dl, "dt"), "code", label)
                        append_fragment(node(dl, "dd"), _MD.render(item["description"]), item_prefix)
                    elif len(dl):
                        append_fragment(dl[-1], _MD.render(item["description"]), item_prefix)
                    else:
                        node(dl, "dt", title or "Description")
                        append_fragment(node(dl, "dd"), _MD.render(item["description"]), item_prefix)
            elif body := block.get("markdown"):
                append_fragment(parent, _MD.render(body), prefix)
        self.render_attachments(parent, record, ("explanation", "example") if is_page else SLOTS[1:])
        for media in record.get("media", ()):
            p = node(parent, "p", **{"data-origin": str(self.root / "_api")})
            if target in media["targets"] or (target == "astro" and "web" in media["targets"]):
                node(p, "img", src=media["src"], alt=media["alt"])
            else:
                p.text = media["alt"]
            if media.get("caption"):
                node(parent, "p", media["caption"])
        if source := record.get("source"):
            label = f"{source['path']}:{source['line']}"
            p = node(parent, "p", "Source: ", **{"class": "api-source"})
            node(p, "a", label, **{"data-api-source": identity, "data-api-collection": self.id})

    def render_page(self, record, target):
        identity = record["id"]
        is_module = record["kind"] == "module"
        page_id, _ = self.destinations[identity]
        owner = record.get("owner")
        page, section = self.page(page_id, identity, self.destinations[owner][0] if owner else self.id)
        self.introduction(section, record, is_page=True)
        groups = defaultdict(list)
        for member in self.members[identity]:
            group = "Classes" if is_module and member["kind"] == "class" else GROUPS.get(member["kind"], "Declarations")
            groups[group].append(member)
        for group, members in groups.items():
            group_section = node(section, "section", **{"class": "api-group"})
            node(group_section, "h2", group, id=slugify(group))
            listing = node(group_section, "ul", **{"class": "api-summary"})
            for member in members:
                item = node(listing, "li")
                self.reference(item, member["id"], member["name"]).tail = " "
                signatures = member.get("signatures", [])
                if signatures:
                    node(item, "code", signatures[0], **{"class": "api-summary-signature"})
                if brief := member["effective_brief"]:
                    node(item, "p", brief)
        if inherited := record.get("inherited"):
            block = node(section, "section")
            node(block, "h2", "Inherited members", id="inherited")
            listing = node(block, "ul")
            for inherited_id in inherited:
                self.reference(node(listing, "li"), inherited_id, inherited_id)
        if is_module:
            aliases = [alias for alias in self.aliases if alias.rpartition(".")[0] == identity]
            if aliases:
                block = node(section, "section")
                node(block, "h2", "Public aliases", id="aliases")
                listing = node(block, "ul")
                for alias in aliases:
                    self.reference(node(listing, "li"), alias, alias.rpartition(".")[2])
        self.detail(section, record, target, is_page=True)
        if any(member["kind"] != "class" for member in self.members[identity]):
            details = node(section, "section", **{"class": "api-details"})
            node(details, "h2", "Member details", id="details", **{"class": "toc-skip"})
            for group, members in groups.items():
                for member in members:
                    if member["kind"] == "class":
                        continue
                    item = node(details, "section", **{"class": "api-member",
                                                       "data-api-details-for": page_id + "--" + slugify(group)})
                    node(item, "h3", member["name"], id=self.destinations[member["id"]][1],
                         **{"class": "toc-skip"})
                    self.detail(item, member, target)
        return page, section

    def pages(self, target):
        page, section = self.page(self.id, self.spec.get("title", "API Reference"))
        index = node(section, "ul")
        for record in self.records.values():
            if record["kind"] == "module":
                self.reference(node(index, "li"), record["id"], record["id"])
        yield page, section
        for record in self.records.values():
            if record["kind"] in ("module", "class"):
                yield self.render_page(record, target)
