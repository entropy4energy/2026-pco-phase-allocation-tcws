"""Independent 800 C TCWS gas balance from the calibrated Sandia traces."""

from argparse import ArgumentParser
import itertools
from pathlib import Path

import numpy as np

from reactor_data import integrate, noise_band, reactor_reader, write_csv

RUNS = [
    ("Fe-lean", "pco_fe_lean", "03"),
    ("Baseline", "pco_baseline", "05"),
    ("Fe-rich", "pco_fe_rich", "05"),
    ("Fe-lean check", "pco_fe_lean", "04"),
]
# Each pair gives dry pre-steam and post-steam times from the steam valve-on
# marker, in seconds. The first pair defines the reported central baseline.
H_EDGES = [
    ((-120, -45), (3645, 3720)),
    ((-150, -75), (3660, 3735)),
    ((-90, -20), (3630, 3690)),
]
# Each pair gives the lookback from laser-off in seconds. The data must
# also be above 1290 C. The first pair defines the central hot baseline.
O_TAILS = [(120, 30), (150, 60), (90, 20), (180, 80)]
O_COOL_EDGES = [
    ((-80, -30), (45, 110)),
    ((-95, -45), (60, 125)),
    ((-65, -15), (30, 95)),
]
def channel(run, feature, gas, marker):
    values = run[feature]["set"]
    time, rate, state = (np.asarray(values[k]) for k in (
        "time", f"{gas}_denoise_corr_umolgs", marker
    ))
    on = np.flatnonzero(state > 0.5)
    assert np.all(np.diff(on) == 1)
    assert np.all(np.diff(time) > 0)
    return time - time[on[0]], rate, time[on[-1] + 1] - time[on[0]]


def region(t, window):
    mask = (t >= window[0]) & (t <= window[1])
    assert np.count_nonzero(mask) >= 30
    return mask


def line(t, y, windows):
    mid = [np.mean(w) for w in windows]
    levels = [np.median(y[region(t, w)]) for w in windows]
    slope = (levels[1] - levels[0]) / (mid[1] - mid[0])
    return levels[0] + slope * (t - mid[0])


def h_baseline_options(t, y):
    for windows in H_EDGES:
        mids = [np.mean(w) for w in windows]
        base = line(t, y, windows)
        yield base
        offsets = [noise_band(t, y, w) for w in windows]
        for left, right in itertools.product(*offsets):
            yield base + np.interp(t, mids, (left, right))


def o_tail(t, y, temperature, stop, tail):
    mask = region(t, (stop - tail[0], stop - tail[1]))
    return np.quantile(y[mask & (temperature >= 1290)], [0.1, 0.5, 0.9])


def spread(center, candidates):
    return max(abs(center - value) for value in candidates) / np.sqrt(3)


def propagate(h, o, uh, uo, rho=0):
    covariance = rho * uh * uo
    ratio = h / o
    ratio_var = (uh**2 + ratio**2 * uo**2 - 2 * ratio * covariance) / o**2
    residual_var = uh**2 + 4 * uo**2 - 4 * covariance
    return ratio, h - 2 * o, np.sqrt(ratio_var), np.sqrt(residual_var)


def one_run(read_sample, name, dataset, run_id):
    run = read_sample(dataset)[run_id]
    meta = run["exmeta"]
    assert meta["test_type"] == "WS CYCLE"
    assert meta["oxidation_temperature"] == ["800.00"]
    th, yh, steam_off = channel(run, "andat02", "H2", "BYPASS")
    to, yo, off = channel(run, "andat03", "O2", "Laser")
    assert abs(steam_off - 3600) < 4
    assert 660 < off < 680
    # Verify the post-steam H2 baseline windows end before TR2 laser-on.
    steam_on_abs = np.asarray(run["andat02"]["set"]["time"]) - th
    laser_on_abs = np.asarray(run["andat03"]["set"]["time"]) - to
    assert laser_on_abs[0] - steam_on_abs[0] > max(w[1][1] for w in H_EDGES)
    assert min(w[1][0] for w in H_EDGES) > steam_off
    temp = np.asarray(run["andat03"]["set"]["PY TEMP"])

    hb = line(th, yh, H_EDGES[0])
    h = integrate(th, yh - hb, 0, 3600)
    h_baselines = [
        integrate(th, yh - base, 0, 3600)
        for base in h_baseline_options(th, yh)
    ]
    h_windows = [
        integrate(th, yh - hb, lag, 3600 + lag)
        for lag in (0, 15, 30)
    ]

    area_window = (55, off)
    ob = o_tail(to, yo, temp, off, O_TAILS[0])[1]
    o = integrate(to, yo - ob, *area_window)
    o_baselines = [
        integrate(to, yo - level, *area_window)
        for tail in O_TAILS for level in o_tail(to, yo, temp, off, tail)
    ]
    o_windows = [
        integrate(to, yo - ob, start, off + shift)
        for start in (45, 55, 65) for shift in (-15, 0, 15)
    ]
    cold = line(to, yo, ((-80, -30), (off + 45, off + 110)))
    gross = integrate(to, yo - cold, *area_window)
    cool_options = []
    for pre, post in O_COOL_EDGES:
        edges = (pre, (off + post[0], off + post[1]))
        mids = [np.mean(w) for w in edges]
        levels = [np.quantile(yo[region(to, w)], [0.1, 0.5, 0.9])
                  for w in edges]
        assert np.max(temp[region(to, edges[0])]) < 1290
        assert np.max(temp[region(to, edges[1])]) < 1290
        for left, right in itertools.product(*levels):
            fit = left + (right-left) * (to-mids[0]) / (mids[1]-mids[0])
            cool_options.append(integrate(to, yo - fit, *area_window))
    cool_windows = [
        integrate(to, yo - cold, start, off + shift)
        for start in (45, 55, 65) for shift in (-15, 0, 15)
    ]
    ug_base = spread(gross, cool_options)
    ug_win = spread(gross, cool_windows)
    ug_inst = 0.0111 * abs(gross)
    ug = np.linalg.norm([ug_base, ug_win, ug_inst])
    subtracted = integrate(to, ob - cold, *area_window)
    np.testing.assert_allclose(gross - subtracted, o, atol=1e-10)

    uh_base = spread(h, h_baselines)
    uo_base = spread(o, o_baselines)
    uh_win = spread(h, h_windows)
    uo_win = spread(o, o_windows)
    uh_inst = 0.0136 * abs(h)
    # One gain applies to measured release and subtraction from that trace.
    uo_inst = 0.0111 * abs(gross - subtracted)
    uh = np.linalg.norm([uh_base, uh_win, uh_inst])
    uo = np.linalg.norm([uo_base, uo_win, uo_inst])
    ratio, residual, ur, ud = propagate(h, o, uh, uo)
    gr, gd, ugr, ugd = propagate(h, gross, uh, ug)
    return dict(
        composition=name, run=run_id, gas_h2=h, u_h2=uh, gas_o2_net=o,
        u_o2=uo, ratio=ratio, u_ratio=ur, residual_h_minus_2o=residual,
        u_residual=ud, gross_o2=gross, u_o2_cool=ug,
        ratio_gross=gr, u_ratio_cool=ugr, residual_cool=gd, u_residual_cool=ugd,
    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    read_sample = reactor_reader(args.data_dir)
    write_csv(args.output_dir / "gas_balance.csv",
              [one_run(read_sample, *run) for run in RUNS])


if __name__ == "__main__":
    main()
