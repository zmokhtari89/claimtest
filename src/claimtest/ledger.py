"""The claim ledger: statements in the paper, each tied to a check that runs.

A claim has
  - an anchor: a short piece of text in the manuscript (a formula, a number,
    a sentence). The paragraph around it is fingerprinted.
  - a check: a shell command, run from the project root. Exit 0 = PASS,
    exit 1 = FAIL, anything else = ERROR.

Status of a claim after `claimtest claims check`:
  PASS     check passed and the paragraph is unchanged since it was accepted
  FAIL     check failed: paper and code/maths disagree
  STALE    check passed, but the paragraph changed since it was accepted;
           a human should re-read it and run `claimtest claims accept <id>`
  NEW      check passed, never accepted
  MISSING  anchor text not found in the manuscript any more
  ERROR    check could not run (crash, timeout, missing tool)
  OPEN     no check yet (a claim written down, to be verified)

Every run is saved with the git commit, so results are reproducible.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import shlex
import subprocess
import time
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import Project
from .latex import paragraph_at


@dataclass
class Claim:
    id: str
    statement: str
    anchor_file: str
    anchor_text: str
    check: str = ""
    expect: str = "pass"  # "pass" or "fail" (a known, documented disagreement)
    timeout: int = 600
    tags: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class Result:
    id: str
    status: str
    line: int | None
    seconds: float
    output: str
    fingerprint: str | None
    expected: str = "pass"


def load_claims(project: Project) -> list[Claim]:
    if not project.claims.is_file():
        return []
    data = tomllib.loads(project.claims.read_text())
    out = []
    for c in data.get("claim", []):
        anchor = c.get("anchor", {})
        out.append(
            Claim(
                id=c["id"],
                statement=c.get("statement", ""),
                anchor_file=anchor.get("file", project.rel(project.manuscript)),
                anchor_text=anchor.get("text", ""),
                check=c.get("check", ""),
                expect=c.get("expect", "pass"),
                timeout=int(c.get("timeout", 600)),
                tags=list(c.get("tags", [])),
                note=c.get("note", ""),
            )
        )
    ids = [c.id for c in out]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise ValueError(f"duplicate claim ids in {project.claims}: {sorted(dup)}")
    return out


def _fp(text: str) -> str:
    norm = " ".join(text.split())
    return hashlib.sha1(norm.encode()).hexdigest()[:12]


def locate(project: Project, claim: Claim) -> tuple[str | None, int | None]:
    """Fingerprint and line of the paragraph holding the anchor."""
    f = (project.root / claim.anchor_file).resolve()
    if not f.is_file() or not claim.anchor_text:
        return None, None
    hit = paragraph_at(f.read_text(errors="replace"), claim.anchor_text)
    if hit is None:
        return None, None
    block, line = hit
    return _fp(block), line


def _lock_path(project: Project) -> Path:
    return project.claims.with_suffix(".lock.json")


def load_lock(project: Project) -> dict[str, str]:
    p = _lock_path(project)
    return json.loads(p.read_text()) if p.is_file() else {}


def accept(project: Project, ids: list[str]) -> list[str]:
    """Record the current paragraph fingerprint as reviewed for these claims."""
    claims = {c.id: c for c in load_claims(project)}
    lock = load_lock(project)
    done = []
    for i in ids:
        if i not in claims:
            raise KeyError(f"unknown claim id {i!r}")
        fp, _ = locate(project, claims[i])
        if fp is None:
            raise ValueError(f"claim {i!r}: anchor not found, cannot accept")
        lock[i] = fp
        done.append(i)
    _lock_path(project).write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    return done


def git_state(root: Path) -> dict:
    def run(*a):
        r = subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None

    return {"commit": run("rev-parse", "--short", "HEAD"), "dirty": bool(run("status", "--porcelain"))}


def run_check(project: Project, claim: Claim, lock: dict[str, str]) -> Result:
    fp, line = locate(project, claim)
    if fp is None:
        return Result(claim.id, "MISSING", None, 0.0, "anchor text not found", None, claim.expect)
    if not claim.check:
        return Result(claim.id, "OPEN", line, 0.0, "no check defined", fp, claim.expect)
    cmd = claim.check.replace("{python}", shlex.quote(project.python))
    t0 = time.time()
    try:
        r = subprocess.run(cmd, shell=True, cwd=project.root, capture_output=True, text=True, timeout=claim.timeout)
        out = (r.stdout + r.stderr).strip()
        code = r.returncode
    except subprocess.TimeoutExpired:
        return Result(claim.id, "ERROR", line, claim.timeout, f"timeout after {claim.timeout}s", fp, claim.expect)
    secs = time.time() - t0
    tail = "\n".join(out.splitlines()[-25:])
    if code == 0:
        status = "PASS" if lock.get(claim.id) == fp else ("STALE" if claim.id in lock else "NEW")
    elif code == 1:
        status = "FAIL"
    else:
        status = "ERROR"
    return Result(claim.id, status, line, round(secs, 2), tail, fp, claim.expect)


def check(project: Project, only: list[str] | None = None) -> dict:
    claims = load_claims(project)
    if only:
        unknown = set(only) - {c.id for c in claims}
        if unknown:
            raise KeyError(f"unknown claim ids: {sorted(unknown)}")
        claims = [c for c in claims if c.id in only]
    lock = load_lock(project)
    results = [run_check(project, c, lock) for c in claims]
    run = {
        "time": dt.datetime.now().isoformat(timespec="seconds"),
        "git": git_state(project.root),
        "results": [asdict(r) for r in results],
    }
    d = project.state_dir / "runs"
    d.mkdir(parents=True, exist_ok=True)
    stamp = run["time"].replace(":", "")
    (d / f"claims-{stamp}.json").write_text(json.dumps(run, indent=2) + "\n")
    # merge into "latest" so partial runs keep other claims' last result
    latest_p = project.state_dir / "latest.json"
    latest = json.loads(latest_p.read_text()) if latest_p.is_file() else {"results": {}}
    for r in run["results"]:
        latest["results"][r["id"]] = {**r, "time": run["time"], "git": run["git"]}
    latest_p.write_text(json.dumps(latest, indent=2) + "\n")
    return run


def latest(project: Project) -> dict[str, dict]:
    p = project.state_dir / "latest.json"
    return json.loads(p.read_text())["results"] if p.is_file() else {}


def verdict(r: dict) -> str:
    """Human label: a FAIL that is expected (documented disagreement) is KNOWN."""
    if r["status"] == "FAIL" and r.get("expected") == "fail":
        return "KNOWN-FAIL"
    if r["status"] in ("PASS", "NEW", "STALE") and r.get("expected") == "fail":
        return "FIXED?"
    return r["status"]
