"""File discovery with ordered Git ignore rules."""

import hashlib
import os
import re
from pathlib import Path

from pathspec import GitIgnoreSpec


def decision(spec, path):
    if any(pattern.include is not None and pattern.match_file(path) for pattern in spec.patterns):
        return spec.match_file(path)
    return None


def discover(base, ignore_files=(), patterns=(), gitignore=False):
    rules = []
    for path in ignore_files:
        rules.extend(Path(path).read_text(encoding="utf-8").splitlines())
    rules.extend(patterns)
    overrides = GitIgnoreSpec.from_lines(rules)

    def walk(directory, inherited):
        local = directory / ".gitignore"
        if gitignore and local.is_file() and not local.is_symlink():
            inherited = [*inherited, (directory, GitIgnoreSpec.from_lines(
                local.read_text(encoding="utf-8").splitlines()))]
        for entry in sorted(directory.iterdir()):
            relative = entry.relative_to(base).as_posix()
            is_directory = entry.is_dir() and not entry.is_symlink()
            tail = "/" if is_directory else ""
            ignored = False
            for origin, spec in inherited:
                match = decision(spec, entry.relative_to(origin).as_posix() + tail)
                if match is not None:
                    ignored = match
            match = decision(overrides, relative + tail)
            if match is not None:
                ignored = match
            if ignored:
                continue
            if is_directory:
                yield from walk(entry, inherited)
            elif entry.is_file() or entry.is_symlink():
                yield entry

    return list(walk(base, []))


def file_ids(paths):
    """Preserve existing anchors, disambiguating filenames that share a slug."""
    slugs = {path: re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-") or "file" for path in paths}
    counts = {}
    for value in slugs.values():
        counts[value] = counts.get(value, 0) + 1
    return {
        path: slug[:160] + ("-" + hashlib.sha256(path.encode()).hexdigest()[:12]
                           if counts[slug] > 1 or len(slug) > 160 else "")
        for path, slug in slugs.items()
    }


def read_file(path, encoding):
    if path.is_symlink():
        return "symlink", os.readlink(path)
    data = path.read_bytes()
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError:
        return "binary", None
    if any(ord(char) < 32 and char not in "\n\r\t" for char in text):
        return "binary", None
    return "text", text
