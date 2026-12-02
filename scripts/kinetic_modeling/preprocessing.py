from pathlib import Path

import numpy as np


def bin_trace(path):
    path = Path(path)
    data = np.genfromtxt(path, delimiter=",", names=True, encoding="ascii")
    expected = ("run_time_s", "bypass_state", "net_h2_rate_umol_g_s", "gross_h2_rate_umol_g_s")
    if data.dtype.names != expected or data.ndim != 1 or len(data) < 2:
        raise ValueError(f"Invalid trace format: {path}")
    if any(not np.isfinite(data[name]).all() for name in expected):
        raise ValueError(f"Nonfinite value in {path}")

    bypass = data["bypass_state"]
    switches = np.flatnonzero((bypass[:-1] == 0) & (bypass[1:] == 1)) + 1
    if len(switches) != 1:
        raise ValueError(f"Expected one recorded steam-valve opening in {path}")
    elapsed = data["run_time_s"] - data["run_time_s"][switches[0]]

    order = np.argsort(elapsed, kind="stable")
    times, group, counts = np.unique(elapsed[order], return_inverse=True, return_counts=True)
    edges = np.arange(0.0, 3601.0, 10.0)
    if times[0] > edges[0] or times[-1] < edges[-1]:
        raise ValueError(f"Trace does not cover the complete 60 min valve window: {path}")

    interior = times[(times > edges[0]) & (times < edges[-1])]
    grid = np.union1d(interior, edges)
    at_edges = np.searchsorted(grid, edges)

    def interval_mean(channel):
        observed = np.bincount(group, weights=data[channel][order]) / counts
        rate = np.interp(grid, times, observed)
        areas = np.diff(grid) * (rate[1:] + rate[:-1]) / 2.0
        cumulative = np.r_[0.0, np.cumsum(areas)]
        return np.diff(cumulative[at_edges]) / np.diff(edges)

    net = interval_mean("net_h2_rate_umol_g_s")
    gross = interval_mean("gross_h2_rate_umol_g_s")
    return edges, net, gross - net
