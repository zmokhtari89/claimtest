"""Claim: t_1/2 = ln 2 / k ~ 1.39 for k = 0.5, and code/simulate.py uses k = 0.5."""
import math, sys
sys.path.insert(0, "code")
import simulate
ok = simulate.k == 0.5 and abs(math.log(2) / simulate.k - 1.39) < 0.005
print("k =", simulate.k, " t_half =", round(math.log(2) / simulate.k, 4))
sys.exit(0 if ok else 1)
