"""Claim: every simulation script uses D = v0^2 / (2 Dr), as in Eq. (eq:model)."""
import importlib, sys
sys.path.insert(0, "code")
ok = True
for name in ("simulate", "simulate_fast"):
    m = importlib.import_module(name)
    want = m.v0**2 / (2 * m.Dr)
    good = abs(m.D - want) < 1e-12
    print(f"{name}: D = {m.D}, paper = {want}  {'ok' if good else 'MISMATCH'}")
    ok &= good
sys.exit(0 if ok else 1)
