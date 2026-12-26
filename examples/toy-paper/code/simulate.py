"""Toy simulation of the paper's model."""
v0 = 1.0
Dr = 0.5
k = 0.5
D = v0**2 / (2 * Dr)


def mass(t, m0=1.0):
    import math
    return m0 * math.exp(-k * t)
