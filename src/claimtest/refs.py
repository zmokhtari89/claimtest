"""Reference checks: cited vs. defined keys, duplicates, missing metadata,
and (opt-in, `--online`) whether each DOI resolves to the title in the .bib.

Online lookups send DOIs only to api.crossref.org, with a generic user agent.
"""
from __future__ import annotations

import difflib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .latex import Document, match_brace


@dataclass
class BibEntry:
    key: str
    type: str
    fields: dict[str, str]
    file: Path
    line: int


def _clean(v: str) -> str:
    v = re.sub(r"[{}]", "", v)
    v = re.sub(r"\\[a-zA-Z]+\s*", "", v)
    return " ".join(v.split())


def parse_bib(path: Path) -> list[BibEntry]:
    text = path.read_text(errors="replace")
    out = []
    for m in re.finditer(r"@(\w+)\s*\{", text):
        typ = m.group(1).lower()
        if typ in ("comment", "string", "preamble"):
            continue
        open_pos = m.end() - 1
        close = match_brace(text, open_pos)
        if close < 0:
            continue
        body = text[open_pos + 1 : close]
        key, _, rest = body.partition(",")
        fields: dict[str, str] = {}
        i = 0
        for fm in re.finditer(r"(\w[\w-]*)\s*=\s*", rest):
            if fm.start() < i:
                continue
            name = fm.group(1).lower()
            j = fm.end()
            if j < len(rest) and rest[j] == "{":
                k = match_brace(rest, j)
                val = rest[j + 1 : k] if k > 0 else ""
                i = k + 1
            elif j < len(rest) and rest[j] == '"':
                k = rest.find('"', j + 1)
                val = rest[j + 1 : k]
                i = k + 1
            else:
                k = re.search(r"[,\n]", rest[j:])
                val = rest[j : j + k.start()] if k else rest[j:]
                i = j + len(val)
            fields[name] = val.strip()
        out.append(BibEntry(key.strip(), typ, fields, path, text.count("\n", 0, m.start()) + 1))
    return out


@dataclass
class RefReport:
    cited: dict[str, list[tuple[int, Path]]]
    entries: dict[str, BibEntry]
    undefined: list[str] = field(default_factory=list)
    unused: list[str] = field(default_factory=list)
    duplicate_keys: list[str] = field(default_factory=list)
    duplicate_dois: list[tuple[str, list[str]]] = field(default_factory=list)
    no_doi: list[str] = field(default_factory=list)
    online: list[dict] = field(default_factory=list)


def analyse(doc: Document, bibs: list[Path]) -> RefReport:
    cited: dict[str, list[tuple[int, Path]]] = {}
    for key, line, f in doc.citations():
        cited.setdefault(key, []).append((line, f))
    entries: dict[str, BibEntry] = {}
    dups = []
    for b in bibs:
        if not b.is_file():
            continue
        for e in parse_bib(b):
            if e.key in entries:
                dups.append(e.key)
            entries[e.key] = e
    rep = RefReport(cited, entries)
    rep.undefined = sorted(k for k in cited if k not in entries)
    rep.unused = sorted(k for k in entries if k not in cited)
    rep.duplicate_keys = sorted(set(dups))
    by_doi: dict[str, list[str]] = {}
    for k, e in entries.items():
        d = e.fields.get("doi", "").lower().strip()
        if d:
            by_doi.setdefault(d, []).append(k)
    rep.duplicate_dois = sorted((d, ks) for d, ks in by_doi.items() if len(ks) > 1)
    rep.no_doi = sorted(
        k for k in cited if k in entries and not entries[k].fields.get("doi")
        and entries[k].type in ("article",)
    )
    return rep


def crossref_title(doi: str, timeout: float = 10.0) -> str | None:
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi)
    req = urllib.request.Request(url, headers={"User-Agent": "claimtest/0.1 (reference checker)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            msg = json.load(r)["message"]
        t = msg.get("title") or [""]
        return t[0]
    except (urllib.error.URLError, KeyError, ValueError, TimeoutError):
        return None


def check_online(rep: RefReport, keys: list[str] | None = None) -> list[dict]:
    """For cited entries with a DOI: does the DOI resolve, and to the same title?"""
    out = []
    for k in keys or sorted(rep.cited):
        e = rep.entries.get(k)
        if not e or not e.fields.get("doi"):
            continue
        doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", e.fields["doi"].strip())
        remote = crossref_title(doi)
        local = _clean(e.fields.get("title", ""))
        if remote is None:
            out.append({"key": k, "doi": doi, "status": "UNRESOLVED", "local": local, "remote": None})
            continue
        sim = difflib.SequenceMatcher(None, local.lower(), _clean(remote).lower()).ratio()
        out.append({"key": k, "doi": doi, "status": "OK" if sim >= 0.8 else "TITLE-MISMATCH",
                    "similarity": round(sim, 2), "local": local, "remote": remote})
    rep.online = out
    return out
