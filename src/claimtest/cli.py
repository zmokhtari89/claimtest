"""Command line: `claimtest <command>`. Run `claimtest -h` for the list."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__, ledger, report
from .config import CLAIMS_TEMPLATE, CONFIG_NAME, TEMPLATE, ConfigError, load

HARNESS_ROOT = Path(__file__).resolve().parents[2]


def _out(text: str, write: str | None):
    if write:
        Path(write).parent.mkdir(parents=True, exist_ok=True)
        Path(write).write_text(text)
        print(f"wrote {write}")
    else:
        sys.stdout.write(text)


def cmd_init(a):
    """Write claimtest.toml and an empty claims.toml into the given folder."""
    d = Path(a.dir)
    d.mkdir(parents=True, exist_ok=True)
    p = d / CONFIG_NAME
    if p.exists():
        sys.exit(f"{p} exists")
    p.write_text(TEMPLATE)
    print(f"wrote {p}  (edit the paths in it)")
    c = d / "claims.toml"
    if c.exists():
        print(f"kept {c}  (already exists)")
    else:
        c.write_text(CLAIMS_TEMPLATE)
        print(f"wrote {c}  (empty claim ledger, with an example in comments)")
    print("next: `claimtest status`")


def cmd_status(a):
    _out(report.status_report(load(a.config)), a.write)


def cmd_tex(a):
    _out(report.tex_report(load(a.config)), a.write)


def cmd_refs(a):
    _out(report.refs_report(load(a.config), online=a.online), a.write)


def cmd_decay(a):
    _out(report.decay_report(load(a.config), a.long), a.write)


def cmd_claims(a):
    project = load(a.config)
    if a.action == "list":
        for c in ledger.load_claims(project):
            fp, line = ledger.locate(project, c)
            where = f"{c.anchor_file}:{line}" if line else f"{c.anchor_file} (anchor NOT FOUND)"
            print(f"{c.id:28s} {where}\n    {c.statement}")
        return
    if a.action == "table":
        _out(report.claims_table(project), a.write)
        return
    if a.action == "accept":
        if not a.ids:
            sys.exit("give claim ids to accept")
        for i in ledger.accept(project, a.ids):
            print(f"accepted {i}")
        return
    # check
    run = ledger.check(project, a.ids or None)
    _out(report.claims_run_report(project, run), a.write)
    bad = [r for r in run["results"] if ledger.verdict(r) in ("FAIL", "ERROR", "MISSING", "FIXED?")]
    sys.exit(1 if bad else 0)


def cmd_install_skills(a):
    """Symlink the harness skills and agents into ~/.claude or a project's .claude."""
    target = Path.home() / ".claude" if a.user else Path(a.project).resolve() / ".claude"
    made = []
    for kind in ("skills", "agents"):
        src_dir = HARNESS_ROOT / "claude" / kind
        if not src_dir.is_dir():
            continue
        (target / kind).mkdir(parents=True, exist_ok=True)
        for src in sorted(src_dir.iterdir()):
            dst = target / kind / src.name
            if dst.is_symlink() or dst.exists():
                if dst.is_symlink() and dst.resolve() == src.resolve():
                    continue
                if not a.force:
                    print(f"skip {dst} (exists; --force to replace)")
                    continue
                dst.unlink() if dst.is_symlink() or dst.is_file() else None
            os.symlink(src, dst)
            made.append(dst)
    for m in made:
        print(f"linked {m}")
    if not made:
        print("nothing to do")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="claimtest", description="Unit tests for the claims in your paper.")
    ap.add_argument("--version", action="version", version=f"claimtest {__version__}")
    ap.add_argument("-c", "--config", help=f"path to {CONFIG_NAME} (default: search upward)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help, write=True):
        p = sub.add_parser(name, help=help, description=help)
        p.set_defaults(fn=fn)
        if write:
            p.add_argument("-w", "--write", metavar="FILE", help="write the report to FILE")
        return p

    p = add("init", cmd_init, f"create {CONFIG_NAME} and an empty claims.toml", write=False)
    p.add_argument("dir", nargs="?", default=".")
    add("status", cmd_status, "dashboard: sections, comments, lint, references, claims")
    add("tex", cmd_tex, "lint the manuscript: labels, figures, captions, placeholders")
    p = add("refs", cmd_refs, "check citations against the .bib files")
    p.add_argument("--online", action="store_true", help="also check DOIs against Crossref (sends DOIs only)")
    p = add("decay", cmd_decay, "audit research code: drifting copies, divergent formulas, junk")
    p.add_argument("--long", type=int, default=400, help="flag scripts longer than this")
    p = add("claims", cmd_claims, "claim ledger: list | check | accept | table")
    p.add_argument("action", choices=["list", "check", "accept", "table"])
    p.add_argument("ids", nargs="*")
    p = add("install-skills", cmd_install_skills, "link Claude Code skills/agents", write=False)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--user", action="store_true", help="into ~/.claude (all projects)")
    g.add_argument("--project", metavar="DIR", help="into DIR/.claude")
    p.add_argument("--force", action="store_true")

    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except (ConfigError, KeyError, ValueError) as e:
        sys.exit(f"claimtest: {e}")


if __name__ == "__main__":
    main()
