"""Turn scans into Markdown reports (readable by people and by agents)."""
from __future__ import annotations

import datetime as dt
import re
import subprocess
from collections import Counter
from pathlib import Path

from . import decay as decay_mod
from . import ledger
from . import refs as refs_mod
from .config import Project
from .latex import Document, placeholders, word_count


def _loc(project: Project, f: Path, line: int | None) -> str:
    return f"{project.rel(f)}:{line}" if line else project.rel(f)


def _short(s: str, n: int = 90) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


# --------------------------------------------------------------------- tex
def tex_findings(project: Project, doc: Document) -> list[tuple[str, str, str]]:
    """(severity, location, message). severity: error | warn | info."""
    out: list[tuple[str, str, str]] = []
    labels = doc.labels()
    label_set = {l for l, _, _ in labels}
    ref_set = set()
    for key, line, f in doc.refs():
        ref_set.add(key)
        if key not in label_set:
            out.append(("error", _loc(project, f, line), f"reference to undefined label `{key}`"))
    seen = Counter(l for l, _, _ in labels)
    for l, line, f in labels:
        if seen[l] > 1:
            out.append(("error", _loc(project, f, line), f"label `{l}` defined {seen[l]} times"))
        elif l not in ref_set and not l.startswith(("sec", "meth")):
            out.append(("info", _loc(project, f, line), f"label `{l}` is never referenced"))
    # figures
    gpaths = [doc.main.parent / g for g in doc.graphics_paths()] + project.graphics_paths + [doc.main.parent]
    for name, line, f in doc.figures():
        cands = [g / name for g in gpaths]
        exts = ["", ".pdf", ".png", ".jpg", ".eps"]
        if not any(Path(str(c) + e).is_file() for c in cands for e in exts):
            out.append(("error", _loc(project, f, line), f"figure file not found: `{name}`"))
    # captions
    macro_pat = re.compile(r"\\(" + "|".join(map(re.escape, project.comment_macros)) + r")\{") if project.comment_macros else None
    for c in doc.captions():
        text = c.arg
        if macro_pat:
            from .latex import macro_calls
            for mc in macro_calls(text, project.comment_macros, c.file):
                text = text.replace(mc.arg, "")
        if word_count(text) < 4:
            out.append(("warn", _loc(project, c.file, c.line), f"caption is empty or only a comment: `{_short(c.arg, 60)}`"))
    # placeholders
    for kind, txt, line, f in placeholders(doc):
        out.append(("warn", _loc(project, f, line), f"{kind}: `{_short(txt, 60)}`"))
    return out


def tex_report(project: Project) -> str:
    doc = Document.load(project.manuscript)
    rows = tex_findings(project, doc)
    order = {"error": 0, "warn": 1, "info": 2}
    rows.sort(key=lambda r: (order[r[0]], r[1]))
    lines = [f"# Manuscript lint: {project.rel(project.manuscript)}", ""]
    c = Counter(r[0] for r in rows)
    lines.append(f"{c['error']} errors, {c['warn']} warnings, {c['info']} notes.\n")
    for sev, loc, msg in rows:
        lines.append(f"- **{sev}** `{loc}` {msg}")
    return "\n".join(lines) + "\n"


# -------------------------------------------------------------------- refs
def refs_report(project: Project, online: bool = False) -> str:
    doc = Document.load(project.manuscript)
    rep = refs_mod.analyse(doc, project.bib)
    L = [f"# References: {', '.join(project.rel(b) for b in project.bib)}", ""]
    L.append(f"{len(rep.cited)} keys cited, {len(rep.entries)} entries in the .bib files.\n")
    missing_bibs = [b for b in project.bib if not b.is_file()]
    for b in missing_bibs:
        L.append(f"- **error** bib file not found: `{project.rel(b)}`")
    if rep.undefined:
        L.append("## Cited but not in the .bib (will print as `?`)")
        for k in rep.undefined:
            locs = ", ".join(f"`{_loc(project, f, l)}`" for l, f in rep.cited[k][:3])
            L.append(f"- `{k}` — {locs}")
        L.append("")
    if rep.duplicate_keys:
        L.append("## Duplicate keys")
        L += [f"- `{k}`" for k in rep.duplicate_keys] + [""]
    if rep.duplicate_dois:
        L.append("## Same DOI under several keys")
        L += [f"- `{d}`: {', '.join(ks)}" for d, ks in rep.duplicate_dois] + [""]
    if rep.no_doi:
        L.append("## Cited articles without a DOI")
        L.append(", ".join(f"`{k}`" for k in rep.no_doi) + "\n")
    L.append(f"## Not cited ({len(rep.unused)} entries)")
    L.append("Usually harmless with a shared .bib file.\n")
    if online:
        res = refs_mod.check_online(rep)
        bad = [r for r in res if r["status"] != "OK"]
        L.append(f"## DOI check against Crossref ({len(res)} DOIs, {len(bad)} problems)")
        for r in bad:
            L.append(f"- **{r['status']}** `{r['key']}` doi:{r['doi']}")
            L.append(f"  - bib: {_short(r['local'])}")
            if r["remote"]:
                L.append(f"  - DOI: {_short(r['remote'])}")
        L.append("")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------- decay
def decay_report(project: Project, long_lines: int = 400) -> str:
    rep = decay_mod.audit(project.code, long_lines)
    L = [f"# Code-decay audit: {', '.join(project.rel(c) for c in project.code)}", ""]
    L.append(f"{len(rep.files)} code files scanned.\n")
    if rep.divergent:
        L.append("## Same name, different formula (check which one the paper uses)")
        for name, ds in sorted(rep.divergent.items()):
            L.append(f"- `{name}`")
            for d in ds:
                L.append(f"  - `{d.expr}` — `{_loc(project, d.file, d.line)}`")
        L.append("")
    if rep.identical:
        L.append("## Identical files (copies)")
        for ps in rep.identical:
            L.append("- " + ", ".join(f"`{project.rel(p)}`" for p in ps))
        L.append("")
    if rep.dup_functions:
        L.append("## Functions defined in several files")
        for n, v in sorted(rep.dup_functions.items()):
            L.append(f"- `{n}`: " + ", ".join(f"`{_loc(project, f, l)}`" for f, l in v))
        L.append("")
    if rep.long_files:
        L.append(f"## Long scripts (> {long_lines} lines)")
        L += [f"- `{project.rel(p)}` ({n})" for p, n in rep.long_files] + [""]
    if rep.junk:
        L.append("## Backup / editor / copy files")
        L += [f"- `{project.rel(p)}`" for p in rep.junk] + [""]
    if rep.checkpoints:
        L.append(f"## Notebook checkpoints: {len(rep.checkpoints)} files (add `.ipynb_checkpoints/` to .gitignore)\n")
    if rep.parse_errors:
        L.append("## Python files that do not parse")
        L += [f"- `{project.rel(p)}`" for p in rep.parse_errors] + [""]
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ claims
def claims_table(project: Project, results: dict[str, dict] | None = None, only_run: bool = False) -> str:
    claims = ledger.load_claims(project)
    if only_run and results is not None:
        claims = [c for c in claims if c.id in results]
    results = results if results is not None else ledger.latest(project)
    L = ["| claim | status | where | last run |", "|---|---|---|---|"]
    for c in claims:
        r = results.get(c.id)
        if r:
            loc = f"{c.anchor_file}:{r['line']}" if r.get("line") else c.anchor_file
            when = f"{r.get('time', '')[:16]} @{(r.get('git') or {}).get('commit')}"
            L.append(f"| `{c.id}` | {ledger.verdict(r)} | `{loc}` | {when} |")
        else:
            L.append(f"| `{c.id}` | not run | `{c.anchor_file}` | |")
    return "\n".join(L) + "\n"


def claims_run_report(project: Project, run: dict) -> str:
    claims = {c.id: c for c in ledger.load_claims(project)}
    g = run["git"]
    L = [f"# Claim check — {run['time']}, commit {g['commit']}{' (uncommitted changes)' if g['dirty'] else ''}", ""]
    res = {r["id"]: {**r, "time": run["time"], "git": g} for r in run["results"]}
    L.append(claims_table(project, res, only_run=True))
    for r in run["results"]:
        v = ledger.verdict(r)
        if v in ("PASS",):
            continue
        c = claims[r["id"]]
        L.append(f"## `{r['id']}` — {v}")
        L.append(f"_{c.statement}_\n")
        if c.note:
            L.append(f"Note: {c.note}\n")
        if v == "STALE":
            L.append("The paragraph changed since this claim was last accepted. Re-read it, then `claimtest claims accept " + r["id"] + "`.\n")
        if v == "NEW":
            L.append("Check passes. Read the paragraph once, then `claimtest claims accept " + r["id"] + "`.\n")
        if r["output"]:
            L.append("```\n" + r["output"] + "\n```\n")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ status
def _git(root: Path, *a) -> str:
    r = subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def status_report(project: Project) -> str:
    doc = Document.load(project.manuscript)
    L = [f"# {project.name} — status ({dt.date.today().isoformat()})", ""]
    last = _git(project.root, "log", "-1", "--format=%h %ad %an: %s", "--date=short")
    dirty = _git(project.root, "status", "--porcelain")
    L.append(f"- Manuscript: `{project.rel(project.manuscript)}` ({len(doc.files)} file(s))")
    if last:
        L.append(f"- Last commit: {last}")
        L.append(f"- Uncommitted files: {len(dirty.splitlines()) if dirty else 0}")
    L.append("")

    # sections
    L.append("## Sections")
    L.append("| section | line | words |")
    L.append("|---|---|---|")
    body = doc.body(doc.main)
    secs = [s for s in doc.sections() if s[3] == doc.main]
    lines = body.split("\n")
    allsecs = sorted([(t, l) for kind, t, l, _f in secs if kind == "section"], key=lambda x: x[1])
    end_doc = next((i for i, l in enumerate(lines, 1) if "\\end{document}" in l), len(lines))
    for i, (title, line) in enumerate(allsecs):
        nxt = allsecs[i + 1][1] if i + 1 < len(allsecs) else end_doc
        w = word_count("\n".join(lines[line : nxt - 1]))
        L.append(f"| {_short(title, 50)} | {line} | {w} |")
    L.append("")

    # comments and to-dos
    calls = doc.calls(project.comment_macros)
    L.append(f"## Open comments and to-dos ({len(calls)})")
    by = Counter(c.name for c in calls)
    L.append(", ".join(f"`\\{k}`: {v}" for k, v in by.most_common()) + "\n")
    for c in calls[:40]:
        L.append(f"- `\\{c.name}` `{_loc(project, c.file, c.line)}` {_short(c.arg, 100)}")
    if len(calls) > 40:
        L.append(f"- … {len(calls) - 40} more")
    L.append("")

    # lint summary
    rows = tex_findings(project, doc)
    c = Counter(r[0] for r in rows)
    L.append(f"## Lint: {c['error']} errors, {c['warn']} warnings (`claimtest tex` for details)")
    for sev, loc, msg in [r for r in rows if r[0] == "error"][:15]:
        L.append(f"- **{sev}** `{loc}` {msg}")
    L.append("")

    # refs summary
    rep = refs_mod.analyse(doc, project.bib)
    L.append(f"## References: {len(rep.cited)} cited, {len(rep.undefined)} undefined (`claimtest refs`)")
    if rep.undefined:
        L.append(", ".join(f"`{k}`" for k in rep.undefined[:20]))
    L.append("")

    # claims
    claims = ledger.load_claims(project)
    if claims:
        res = ledger.latest(project)
        verdicts = Counter(ledger.verdict(res[c.id]) if c.id in res else "not run" for c in claims)
        L.append(f"## Claims ledger: {len(claims)} claims — " + ", ".join(f"{k}: {v}" for k, v in verdicts.most_common()))
        L.append(claims_table(project, res))
    else:
        L.append("## Claims ledger: empty (add [[claim]] blocks to the claims file, or use the claim-add skill)\n")
    return "\n".join(L) + "\n"
