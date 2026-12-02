"""Select distinct high-mass operating windows and validate recorded phase hits."""
from dataclasses import dataclass

import numpy as np

MIN_MASS = 0.12
MAX_WINDOWS = 3


@dataclass(frozen=True)
class Window:
    center: int
    width: float
    mass: float

    @property
    def start(self):
        return (self.center - self.width / 2) % 360

    @property
    def end(self):
        return (self.center + self.width / 2) % 360

    @property
    def wraps(self):
        return self.end < self.start

    def contains(self, value):
        return (value - self.start) % 360 < self.width

    def report(self):
        return {
            "center_deg": self.center, "start_deg": self.start, "end_deg": self.end,
            "wraps_zero": self.wraps, "mass": round(self.mass, 6),
        }


def separation(first, second):
    return abs((first - second + 180) % 360 - 180)


def find_windows(model, width):
    centers = np.arange(360)
    masses = model.arc_mass(centers - width / 2, width)
    maxima = [
        index for index in range(360)
        if masses[index] >= MIN_MASS and masses[index] >= masses[(index - 1) % 360]
        and masses[index] > masses[(index + 1) % 360]
    ]
    selected = []
    for index in sorted(maxima, key=lambda index: (-masses[index], index)):
        if all(separation(index, window.center) >= width for window in selected):
            selected.append(Window(index, width, float(masses[index])))
        if len(selected) == MAX_WINDOWS:
            break
    return selected


def coverage(angles, windows):
    return sum(any(window.contains(angle) for window in windows) for angle in angles) / len(angles)
