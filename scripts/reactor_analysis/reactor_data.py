"""Input and integration utilities for the calibrated reactor traces."""

import csv
from functools import lru_cache
import json

import numpy as np


def reactor_reader(data_dir):
    root = data_dir / "experimental/sfr/raw_json"

    @lru_cache(None)
    def read_sample(sample):
        with (root / sample / "idata.json").open() as stream:
            return json.load(stream)

    return read_sample


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def integrate(t, y, low, high):
    inside = (t > low) & (t < high)
    time = np.r_[low, t[inside], high]
    rates = np.r_[np.interp(low, t, y), y[inside], np.interp(high, t, y)]
    assert t[0] <= low < high <= t[-1]
    assert np.max(np.diff(time)) < 3
    return np.trapezoid(rates, time)


def noise_band(t, rates, window):
    keep = (t >= window[0]) & (t <= window[1])
    x = t[keep] - np.mean(t[keep])
    y = rates[keep]
    assert len(y) >= 30
    residual = y - np.polyval(np.polyfit(x, y, 1), x)
    return np.quantile(residual, [0.1, 0.9])
