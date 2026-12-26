"""An older copy of simulate.py that drifted: diffusion coefficient differs."""
v0 = 1.0
Dr = 0.5
k = 0.5
D = v0**2 / (4 * Dr)


def mass(t, m0=1.0):
    import math
    return m0 * math.exp(-k * t)
