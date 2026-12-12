"""Extract the public Python API without importing the documented package."""

import griffe


def text(value):
    return "" if value is None else str(value)


def public(member, owner):
    if owner.is_module and owner.exports is not None:
        return member.name in owner.exports
    if member.name.startswith("_"):
        return False
    return not member.is_alias or not owner.is_module or member.is_public or (
        owner.is_init_module and member.target_path.startswith(owner.path + ".")
    )


def declaration(obj):
    if obj.is_function:
        variants = [*(getattr(obj, "overloads", None) or ()), obj]
        signatures = [(("async " if "async" in item.labels else "") + "def " + item.signature())
                      for item in variants]
        return list(dict.fromkeys(signatures))
    if obj.is_class:
        bases = ", ".join(map(str, obj.bases))
        signatures = ["class " + obj.name + (f"({bases})" if bases else "")]
        if constructor := obj.signature():
            signatures.append(constructor)
        return signatures
    if obj.is_attribute or obj.kind.value == "type alias":
        annotation = text(getattr(obj, "annotation", None))
        value = text(getattr(obj, "value", None))
        signatures = [obj.name + (f": {annotation}" if annotation else "") + (f" = {value}" if value else "")]
        if setter := getattr(obj, "setter", None):
            signatures.append("setter " + setter.signature())
        return signatures
    return []


def doc_body(obj):
    doc = obj.docstring
    if not doc:
        return []
    sections = []
    for section in doc.parse("google", warnings=False):
        kind = section.kind.value
        value = section.value
        if kind == "text":
            sections.append({"markdown": value})
        elif kind == "examples":
            body = []
            for example_kind, contents in value:
                body.append("~~~python\n" + contents + "\n~~~" if example_kind.value == "examples" else contents)
            sections.append({"title": "Examples", "markdown": "\n\n".join(body)})
        elif isinstance(value, list):
            sections.append({"title": section.title or kind.replace("_", " ").capitalize(), "items": [
                {"name": text(getattr(item, "name", None)), "type": text(getattr(item, "annotation", None)),
                 "default": text(getattr(item, "default", None)), "description": text(item.description)}
                for item in value
            ]})
        elif hasattr(value, "description"):
            sections.append({"title": section.title or kind.capitalize(), "markdown": value.description})
        elif isinstance(value, str):
            sections.append({"title": section.title or kind.capitalize(), "markdown": value})
    return sections


def extract(root, modules):
    if not hasattr(griffe.Class, "signature"):
        raise ValueError("Python API extraction requires Griffe 1.15")
    loader = griffe.GriffeLoader(search_paths=[root], allow_inspection=False)
    try:
        selected = [loader.load(name, try_relative_path=False) for name in modules]
        loader.resolve_aliases(implicit=True, external=True)
    except (griffe.LoadingError, ModuleNotFoundError, KeyError) as exc:
        raise ValueError(f"could not load Python modules from {root}: {exc}") from exc

    records, by_id, aliases, diagnostics = [], {}, {}, []
    enum_bases = {"enum.Enum", "enum.IntEnum", "enum.Flag", "enum.IntFlag", "enum.StrEnum"}

    def target(member):
        try:
            return member.final_target if member.is_alias else member
        except (griffe.AliasResolutionError, griffe.CyclicAliasError):
            diagnostics.append(f"{member.path}: unresolved export {member.target_path}")
            return None

    def add(obj, owner, module, exposed):
        identity = obj.path
        if exposed != identity:
            aliases[exposed] = identity
        if identity in by_id:
            return

        kind = obj.kind.value
        bases = []
        inherited = {}
        if obj.is_class:
            bases = [{"name": str(base), "id": getattr(base, "canonical_path", str(base))}
                     for base in obj.bases]
            try:
                ancestors = obj.mro()
            except ValueError as exc:
                diagnostics.append(f"{identity}: {exc}")
                ancestors = []
            for base in ancestors:
                for name, member in base.members.items():
                    if name not in inherited and public(member, base):
                        defining = target(member)
                        if defining is not None:
                            inherited[name] = defining.path
        elif "property" in obj.labels or "cached-property" in obj.labels:
            kind = "property"
        elif obj.is_function and obj.parent.is_class:
            kind = "method"
        elif obj.is_attribute:
            if obj.parent.is_class and obj.value is not None and any(
                getattr(base, "canonical_path", str(base)) in enum_bases
                for parent in [obj.parent, *obj.parent.resolved_bases] for base in parent.bases
            ):
                kind = "enum-value"
            elif obj.name.isupper():
                kind = "constant"

        source = None
        path = obj.filepath
        if not isinstance(path, list) and path.resolve().is_relative_to(root):
            line = obj.lineno or 1
            source = {"path": path.resolve().relative_to(root).as_posix(),
                      "line": line, "end_line": obj.endlineno or line}
        record = {
            "id": identity, "name": obj.name, "owner": owner, "module": module, "kind": kind,
            "signatures": declaration(obj), "bases": bases, "source": source,
            "annotation": text(getattr(obj, "annotation", None)),
            "default": text(getattr(obj, "value", None)),
            "docstring": obj.docstring.value if obj.docstring else "", "body": doc_body(obj),
            "inherited": [ref for name, ref in inherited.items() if name not in obj.members],
            "overrides": {name: ref for name, ref in inherited.items() if name in obj.members},
        }
        by_id[identity] = record
        records.append(record)
        if obj.is_class or obj.is_module:
            for member in obj.members.values():
                if not public(member, obj):
                    continue
                defined = target(member)
                if defined is not None and not defined.is_module:
                    add(defined, identity, module, exposed + "." + member.name)

    for name, module in zip(modules, selected):
        if not module.is_module:
            raise ValueError(f"{name} is not a Python module")
        add(module, None, module.path, name)

    # A re-export of a class also exports its declared descendants.
    for name, identity in list(aliases.items()):
        if by_id[identity]["kind"] == "class":
            prefix = identity + "."
            for child in by_id:
                if child.startswith(prefix):
                    aliases.setdefault(name + child[len(identity):], child)

    return {"version": 1, "records": records, "aliases": aliases, "diagnostics": diagnostics}
