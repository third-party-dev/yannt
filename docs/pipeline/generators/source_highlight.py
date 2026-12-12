"""Pygments highlighting and palettes shared by every publishing target."""

import fnmatch
import html
import re
from collections import defaultdict

from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name, get_lexer_for_filename, guess_lexer
from pygments.lexers.special import TextLexer
from pygments.styles import get_style_by_name
from pygments.token import STANDARD_TYPES, string_to_tokentype
from pygments.util import ClassNotFound


class Highlight:
    def __init__(self, scope, config):
        if not isinstance(config, dict) or set(config) - {"light", "dark", "lexers"}:
            raise ValueError("highlight config accepts light, dark, and lexers mappings")
        if not isinstance(config.get("lexers", {}), dict):
            raise ValueError("lexers must map filename patterns to Pygments aliases")
        if any(not isinstance(pattern, str) or not isinstance(alias, str)
               for pattern, alias in config.get("lexers", {}).items()):
            raise ValueError("lexer patterns and aliases must be strings")
        for mode in ("light", "dark"):
            palette = config.get(mode, {})
            if not isinstance(palette, dict) or set(palette) - {"style", "colors"}:
                raise ValueError(f"{mode} accepts a style name and a colors mapping")
            if not isinstance(palette.get("colors", {}), dict):
                raise ValueError(f"{mode}.colors must be a mapping")
            if not isinstance(palette.get("style", ""), str):
                raise ValueError(f"{mode}.style must be a Pygments style name")
            if any(not isinstance(name, str) for name in palette.get("colors", {})):
                raise ValueError(f"{mode}.colors keys must be token names")
        self.scope = scope
        self.config = config
        self.formatter = HtmlFormatter(classprefix="tok-")
        self.overrides = config.get("lexers", {})
        for alias in self.overrides.values():
            get_lexer_by_name(alias)

    def lexer(self, path, text):
        for pattern, alias in self.overrides.items():
            if fnmatch.fnmatchcase(path, pattern):
                return get_lexer_by_name(alias)
        try:
            return get_lexer_for_filename(path, text)
        except ClassNotFound:
            try:
                return guess_lexer(text)
            except ClassNotFound:
                return TextLexer()

    def css(self):
        rules = []
        base = ".code." + self.scope
        for mode, default in (("light", "default"), ("dark", "monokai")):
            palette = self.config.get(mode, {})
            style = get_style_by_name(palette.get("style", default))
            selector = base if mode == "light" else 'html[data-theme="dark"] ' + base
            formatter = HtmlFormatter(style=style, classprefix="tok-")
            rules.extend(line for line in formatter.get_style_defs(selector).splitlines()
                         if line.startswith(selector))
            foreground = style.style_for_token(string_to_tokentype("Text"))["color"]
            rules.append(selector + " { color: " + (("#" + foreground) if foreground else
                         ("#f8f8f2" if mode == "dark" else "#222222")) + "; }")
            for token_name, color in palette.get("colors", {}).items():
                if not isinstance(color, str) or not re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", color):
                    raise ValueError(f"invalid {mode} color for {token_name}: use a hex color")
                if token_name == "background":
                    target, property_name = selector, "background-color"
                elif token_name == "foreground":
                    target, property_name = selector, "color"
                else:
                    token = string_to_tokentype(token_name)
                    if token not in STANDARD_TYPES:
                        raise ValueError(f"unknown highlighting token: {token_name}")
                    classes = [self.formatter._get_css_class(child) for child in STANDARD_TYPES if child in token]
                    target = ", ".join(selector + " ." + name for name in classes if name)
                    property_name = "color"
                    if not target:
                        target = selector
                rules.append(target + " { " + property_name + ": " + color + "; }")
        return "\n".join(rules)

    def lines(self, path, text):
        spans = defaultdict(list)
        line, column, offset = 1, 0, 0
        for start, token_type, value in self.lexer(path, text).get_tokens_unprocessed(text):
            skipped = text[offset:start]
            if "\n" in skipped:
                line += skipped.count("\n")
                column = len(skipped.rsplit("\n", 1)[1])
            else:
                column += len(skipped)
            cls = self.formatter._get_css_class(token_type)
            chunks = value.split("\n")
            for index, chunk in enumerate(chunks):
                if chunk and cls:
                    spans[line].append((column, column + len(chunk), cls))
                column += len(chunk)
                if index < len(chunks) - 1:
                    line += 1
                    column = 0
            offset = start + len(value)
        return spans


def render_line(text, styles, references, destination):
    """Split at both token and reference boundaries without changing the text."""
    cuts = {0, len(text)}
    for start, end, _ in styles:
        cuts.update((start, end))
    for ref in references:
        cuts.update((ref["start"], ref["end"]))
    boundaries = sorted(cuts)
    pieces = []
    style_index = ref_index = 0
    for start, end in zip(boundaries, boundaries[1:]):
        while style_index < len(styles) and styles[style_index][1] <= start:
            style_index += 1
        while ref_index < len(references) and references[ref_index]["end"] <= start:
            ref_index += 1
        piece = html.escape(text[start:end])
        if style_index < len(styles) and styles[style_index][0] <= start:
            piece = f'<span class="{styles[style_index][2]}">{piece}</span>'
        if ref_index < len(references) and references[ref_index]["start"] <= start:
            href = destination(references[ref_index])
            piece = f'<a href="{html.escape(href, quote=True)}">{piece}</a>'
        pieces.append(piece)
    return "".join(pieces)
