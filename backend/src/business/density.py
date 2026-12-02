"""Equal-weight circular von Mises kernels."""
from math import log, pi

import numpy as np
from scipy.special import i0
from scipy.stats import vonmises

CONCENTRATION = 64.0


class CircularDensity:
    def __init__(self, angles):
        self.samples = np.deg2rad(angles)
        self.log_normalizer = log(2 * pi * i0(CONCENTRATION))

    def pdf(self, degrees):
        delta = np.deg2rad(degrees)[..., None] - self.samples
        return np.exp(CONCENTRATION * np.cos(delta) - self.log_normalizer).mean(axis=-1)

    def arc_mass(self, starts, width_deg):
        center_relative = np.deg2rad(starts)[..., None] - self.samples
        start = (center_relative + pi) % (2 * pi) - pi
        end = start + np.deg2rad(width_deg)
        kernels = vonmises.cdf(end, CONCENTRATION) - vonmises.cdf(start, CONCENTRATION)
        return np.asarray(kernels).mean(axis=-1).clip(0, 1)
