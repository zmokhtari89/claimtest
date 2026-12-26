"""A small, dependency-free LaTeX scanner.

Not a full parser: it finds the things a manuscript audit needs (macros with
brace arguments, citations, labels and references, figures, placeholders)
while keeping line numbers, so every finding points to `file:line`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_COMMENT = re.compile(r"(?<!\\)%.*")


def strip_comments(text: str) -> str:
    """Remove `% ...` comments, keep line structure (and so line numbers)."""
    return "\n".join(_COMMENT.sub("", line) for line in text.split("\n"))


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def match_brace(text: str, open_pos: int) -> int:
    """Index of the `}` matching the `{` at open_pos, or -1."""
    depth = 0
    i = open_pos
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


@dataclass
class MacroCall:
    name: str
    arg: str
    line: int
    file: Path


def macro_calls(text: str, names: list[str], file: Path) -> list[MacroCall]:
    """All `\\name[opt]{arg}` calls; `arg` is the brace content."""
    if not names:
        return []
    pat = re.compile(r"\\(" + "|".join(map(re.escape, names)) + r")\*?(?![A-Za-z])\s*(\[[^\]]*\])?\s*\{")
    out = []
    for m in pat.finditer(text):
        open_pos = m.end() - 1
        close = match_brace(text, open_pos)
        if close < 0:
            continue
        out.append(MacroCall(m.group(1), text[open_pos + 1 : close], line_of(text, m.start()), file))
    return out


@dataclass
class Document:
    """A manuscript with its \\input / \\include files resolved."""

    main: Path
    files: dict[Path, str]  # comment-stripped text per file
    raw: dict[Path, str]

    @classmethod
    def load(cls, main: Path) -> "Document":
        files: dict[Path, str] = {}
        raw: dict[Path, str] = {}

        def visit(p: Path):
            p = p.resolve()
            if p in files or not p.is_file():
                return
            r = p.read_text(errors="replace")
            raw[p] = r
            t = strip_comments(r)
            files[p] = t
            for m in re.finditer(r"\\(?:input|include|subfile)\{([^}]+)\}", t):
                name = m.group(1)
                child = (p.parent / name)
                if child.suffix != ".tex":
                    child = child.with_suffix(".tex")
                visit(child)

        visit(main)
        return cls(main.resolve(), files, raw)

    def body(self, p: Path) -> str:
        """Text after \\begin{document} for the main file (whole file otherwise)."""
        t = self.files[p]
        if p == self.main:
            i = t.find("\\begin{document}")
            if i >= 0:
                return "\n" * t.count("\n", 0, i) + t[i:]
        return t

    def calls(self, names: list[str]) -> list[MacroCall]:
        out = []
        for p in self.files:
            out += macro_calls(self.body(p), names, p)
        return out

    # --- specific scans ---------------------------------------------------
    def citations(self) -> list[tuple[str, int, Path]]:
        out = []
        for c in self.calls(["cite", "citep", "citet", "citealp", "citeauthor", "nocite", "parencite", "textcite", "autocite"]):
            for key in c.arg.split(","):
                key = key.strip()
                if key:
                    out.append((key, c.line, c.file))
        return out

    def labels(self) -> list[tuple[str, int, Path]]:
        return [(c.arg.strip(), c.line, c.file) for c in self.calls(["label"])]

    def refs(self) -> list[tuple[str, int, Path]]:
        out = []
        for c in self.calls(["ref", "eqref", "cref", "Cref", "autoref", "pageref"]):
            for key in c.arg.split(","):
                if key.strip():
                    out.append((key.strip(), c.line, c.file))
        # \hyperref[label]{text}
        for p in self.files:
            t = self.body(p)
            for m in re.finditer(r"\\hyperref\[([^\]]+)\]", t):
                out.append((m.group(1), line_of(t, m.start()), p))
        return [r for r in out if not r[0].startswith("http")]

    def graphics_paths(self) -> list[str]:
        out = []
        for p in self.files:
            for m in re.finditer(r"\\graphicspath\{((?:\{[^}]*\})+)\}", self.files[p]):
                out += re.findall(r"\{([^}]*)\}", m.group(1))
        return out

    def figures(self) -> list[tuple[str, int, Path]]:
        return [(c.arg.strip(), c.line, c.file) for c in self.calls(["includegraphics"])]

    def captions(self) -> list[MacroCall]:
        return self.calls(["caption"])

    def sections(self) -> list[tuple[str, str, int, Path]]:
        out = []
        for c in self.calls(["section", "subsection"]):
            out.append(("section" if c.name == "section" else "subsection", c.arg, c.line, c.file))
        return out


PLACEHOLDERS = [
    (re.compile(r"\((?:ref|refs|citation)\)|\[(?:ref|refs|citation)\]", re.I), "citation placeholder"),
    (re.compile(r"\.{5,}"), "dotted placeholder"),
    (re.compile(r"\?\?\?|\bXXX\b|\bTBD\b|\bTODO\b"), "TODO marker"),
]
_URL = re.compile(r"https?://\S+")


def placeholders(doc: Document) -> list[tuple[str, str, int, Path]]:
    """Unfinished text: citation placeholders, '......', bare URLs in prose."""
    out = []
    for p in doc.files:
        body = doc.body(p)
        for i, line in enumerate(body.split("\n"), 1):
            for pat, kind in PLACEHOLDERS:
                for m in pat.finditer(line):
                    out.append((kind, m.group(0), i, p))
            for m in _URL.finditer(line):
                before = line[: m.start()]
                if not re.search(r"\\(url|href|doi)\{\s*$", before):
                    out.append(("bare URL in text", m.group(0)[:60], i, p))
    return out


def word_count(text: str) -> int:
    t = re.sub(r"\$[^$]*\$", " ", text)
    t = re.sub(r"\\begin\{(equation|align|subequations|figure)\*?\}.*?\\end\{\1\*?\}", " ", t, flags=re.S)
    t = re.sub(r"\\[A-Za-z]+\*?(\[[^\]]*\])?", " ", t)
    return len(re.findall(r"[A-Za-z]{2,}", t))


def paragraph_at(raw: str, needle: str) -> tuple[str, int] | None:
    """The paragraph (blank-line delimited block) that contains `needle`,
    compared with whitespace normalised.
    Returns (block, line of the needle) or None."""
    norm = lambda s: re.sub(r"\s+", " ", s).strip()
    target = norm(needle)
    if not target:
        return None
    pos = 0
    for b in re.split(r"\n\s*\n", raw):
        start = raw.find(b, pos)
        pos = start + len(b)
        if target in norm(b):
            # line of the needle: first line from which the rest of the block matches
            lines = b.split("\n")
            hit = 0
            for i in range(len(lines)):
                if target in norm("\n".join(lines[i:])):
                    hit = i
                else:
                    break
            return b, line_of(raw, start) + hit
    return None
