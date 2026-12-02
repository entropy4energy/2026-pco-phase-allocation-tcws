"""Direct oxygen capacity and fixed-model uncertainty propagation."""

from argparse import ArgumentParser
import itertools
from math import hypot, sqrt
from pathlib import Path

import numpy as np

from background_1100c import calculate
from reactor_data import integrate, reactor_reader, read_csv as read, write_csv

FLOW_FRACTION = 0.0182  # Existing SI estimate for direct O2 cycles.


def key(row, temp_name):
    return float(row["xFe"]), int(float(row[temp_name]))


def load_table(root, subdir, filename, temp):
    return {
        key(r, temp): r
        for r in read(root / subdir / "figure_data" / filename)
    }


def joint_yields(data_dir):
    rows = calculate(data_dir)
    estimates = []
    for r in rows:
        # S11 is already a corrected-yield estimate. The perturbation table
        # supplies the correction alone. Its covariance with the yield fit
        # and how much S11 already includes are unavailable.
        sample = r["specimen"]
        h = float(r["s11_yield_umol_g"])
        sy = float(r["s11_u_base_umol_g"])
        sc = float(r["u_base_converted_umol_g"])
        si = float(r["s11_u_instrument_umol_g"])
        scale = float(r["u_base_ml"]) / sc
        central = float(r["central_ml"])
        perturbed = [float(r[k]) for k in ("fit_1_ml",
                                           "fit_2_ml")]
        estimate = dict(
            composition=sample, yield_umol_g=h, u_s11=hypot(sy, si),
            u_correction_baseline=sc, u_shared_instrument=si,
            u_overlap_scenario=hypot(max(sy, sc), si),
            u_distinct_cancel=hypot(abs(sy - sc), si),
            u_distinct_independent=hypot(hypot(sy, sc), si),
            u_upper_scenario=hypot(sy + sc, si),
            fixed_gross_yield_perturb_1=h - (perturbed[0] - central) / scale,
            fixed_gross_yield_perturb_2=h - (perturbed[1] - central) / scale,
        )
        estimates.append(estimate)
    return estimates


def anchors(t, y, left, right):
    keep = (left <= t) & (t <= right)
    assert np.count_nonzero(keep) >= 25
    return np.quantile(y[keep], [0.1, 0.5, 0.9]), np.mean(t[keep])


def cycle_intervals(t, laser):
    edges = np.flatnonzero(np.diff(laser > 0.5)) + 1
    return t[edges].reshape(-1, 2)


def aggregate(t, flow, windows):
    return np.mean([abs(integrate(t, flow, a, b)) for a, b in windows])


def direct_capacity(read_sample, condition, source):
    folder, run, n, central = source
    record = read_sample(folder)[run]
    feature = record["andat01"]
    signed_areas = feature["anmeta"]["area_umolgs"][:n]
    assert round(float(np.mean(np.abs(signed_areas))), 1) == central
    assert record["exmeta"]["test_type"] == "OXYGEN CYCLE"
    s = feature["set"]
    t, y, laser = map(np.asarray, (
        s["time"], s["O2_denoise_corr_umolgs"], s["Laser"]
    ))

    cycles = cycle_intervals(t, laser)
    windows, variants = [], []
    for i, (on, off) in enumerate(cycles):
        next_on = cycles[i + 1][0] if i + 1 < len(cycles) else None
        # Leave one minute before reheating or five seconds at trace end
        # to bracket the uptake tail without crossing the next reaction.
        end = next_on - 60 if next_on is not None else t[-1] - 5
        pre, pre_time = anchors(t, y, max(t[0], on - 75), on - 4)
        if len(windows) + 1 < n:
            post, post_time = anchors(t, y, end - 65, end - 5)
            lines = [np.interp(t, (pre_time, post_time), (p, q))
                     for p, q in itertools.product(pre, post)]
        else:
            # This selected Fe-rich reduction export ends at laser-off.
            lines = list(pre)
        variants.append(lines + [*pre, 0.0])
        windows.append((on, off))
        if len(windows) < n:
            windows.append((off, end))
    assert len(windows) == n
    nominal = aggregate(t, y, windows)
    feature_rows = []
    for i, ((a, b), archived_value) in enumerate(zip(windows, signed_areas)):
        val = integrate(t, y, a, b)
        alt = [integrate(t, y - base, a, b) for base in variants[i // 2]]
        feature_rows.append(dict(
            condition=condition, archive_folder=folder, run=run,
            feature_index=i + 1, step="reduction" if i % 2 == 0 else "uptake",
            selected_archived_umol_g=archived_value,
            marker_area_umol_g=val, marker_start_s=a, marker_end_s=b,
            alt_baseline_min_umol_g=min(alt), alt_baseline_max_umol_g=max(alt),
        ))

    # Use a common baseline within each reduction/oxidation pair. Extremize
    # the mean across independent cycles by choosing each cycle's extrema.
    bounds = []
    for i, options in enumerate(variants):
        pair = windows[2 * i:2 * i + 2]
        area = [sum(abs(integrate(t, y - base, a, b)) for a, b in pair)
                for base in options]
        bounds.append((min(area), max(area)))
    lo, hi = np.sum(bounds, axis=0) / n
    base_halfwidth = max(nominal - lo, hi - nominal)

    timing = []
    for start_shift, off_shift, end_shift in itertools.product(
        (-10, 0, 10), (-10, 0, 10), (-20, 0, 20)
    ):
        varied = []
        for i, (lo_t, hi_t) in enumerate(windows):
            a = lo_t + (start_shift if i % 2 == 0 else off_shift)
            b = hi_t + (off_shift if i % 2 == 0 else end_shift)
            varied.append((max(a, t[0]), min(b, t[-1])))
        timing.append(aggregate(t, y, varied))
    timing_halfwidth = max(abs(x - nominal) for x in timing)

    alternate = None
    if folder == "pco_fe_rich" and run == "08":
        alternate = np.mean(np.abs(record["andat02"]["anmeta"]["area_umolgs"]))
    uptake = np.mean(np.abs(signed_areas[1::2])) if n > 1 else None
    # The Fe-rich 800 C uptake is archived but not in the selected mean.
    uptake_comparison = uptake
    if uptake is None:
        uptake_comparison = abs(record["andat02"]["anmeta"]["area_umolgs"][0])
    alt_deviation = abs(alternate - central) if alternate is not None else 0
    # Sum baseline and timing half-widths to avoid assuming independent
    # baseline and integration-window choices, then apply one rectangle.
    # Treat independent reconstruction drift / saved alternative as a
    # sensitivity floor rather than counting the window difference twice.
    processing = max(base_halfwidth + timing_halfwidth,
                     abs(nominal - central), alt_deviation) / sqrt(3)
    instrument = FLOW_FRACTION * central  # Common gain on signed features.
    values = dict(
        condition=condition, c_o2=central, u_capacity=hypot(processing,
                                                          instrument),
        u_processing=processing, u_instrument=instrument,
        marker_capacity=nominal, baseline_halfwidth=base_halfwidth,
        timing_halfwidth=timing_halfwidth, alt_saved_capacity=alternate,
        archive_reduction_mean=np.mean(np.abs(signed_areas[::2])),
        archive_uptake_mean=uptake, uptake_only_comparison=uptake_comparison,
    )
    return values, feature_rows


def propagate(row, values, d, p, inventory, h_u, h_upper):
    mass = float(p["m_ref_g"])
    n_spin = float(p["ncat_spinel_mol"])
    e_h = float(d["HALITE_contribution_final"])
    pc = float(d["SPINEL_contribution_PCLE"])
    deep = float(d["SPINEL_contribution_C5"])
    gap = deep - pc
    slope = 1e6 * n_spin / mass * (
        float(p["spinel_reduced_local_O_per_cation"])
        - float(p["spinel_reduced_deep_O_per_cation"])
    )
    lam = float(row["reduction_depth"])
    c = values["c_o2"]
    assert abs((e_h + pc + lam*gap) - c) < 1e-6
    inv = float(inventory["Y_inventory_umol_g"]) + slope * (
        lam - float(inventory["lambda_R"])
    )
    eq = float(row["capacity_umol_g"])
    h = float(row["stage_yield_umol_g"])
    u_c = values["u_capacity"]
    u_lam = u_c / gap
    u_eq = slope * u_lam
    # Both inventory and equilibrium capacity depend on the same
    # reduced oxygen content, so their displacements are identical.
    u_rec = abs(inv - eq) * u_eq / inv**2
    eta_h = 100 * h_u / eq
    eta_h_upper = 100 * h_upper / eq
    eta_capacity = 100 * h * u_eq / eq**2
    spinel_factor = 2 * mass / (1e6 * n_spin)
    values.update(
        lambda_anchor=lam, u_lambda=u_lam, oxygen_inventory_h2eq=inv,
        u_oxygen_inventory=u_eq, steam_capacity_h2=eq, u_steam_capacity=u_eq,
        recoverability_pct=100 * eq / inv, u_recoverability_pp=100 * u_rec,
        utilization_pct=100 * h / eq,
        u_utilization_s11_pp=hypot(eta_h, eta_capacity),
        u_utilization_h2_upper_pp=hypot(eta_h_upper, eta_capacity),
        u_utilization_h2_upper_max_cov_pp=eta_h_upper + eta_capacity,
        spinel_oxygen_per_cation=(c - e_h) * spinel_factor,
        u_spinel_oxygen_per_cation=u_c * spinel_factor,
        spinel_fraction_capacity=(c - e_h) / c,
    )
    for rule, selected in (
        ("release_only", values["archive_reduction_mean"]),
        ("uptake_only", values["uptake_only_comparison"]),
    ):
        dl = (selected - c) / gap
        adjusted_equilibrium = eq + slope * dl
        values.update({
            f"{rule}_lambda": lam + dl,
            f"{rule}_steam_capacity": adjusted_equilibrium,
            f"{rule}_recoverability_pct": (
                100 * adjusted_equilibrium / (inv + slope * dl)
            ),
            f"{rule}_utilization_pct": 100 * h / adjusted_equilibrium,
            f"{rule}_spinel_per_cation": (selected - e_h) * spinel_factor,
            f"{rule}_spinel_fraction": (selected - e_h) / selected,
        })


def composition_contrasts(output):
    rows = []
    for temp in ("800C", "1100C"):
        group = [r for r in output if r["condition"].endswith(temp)]
        for first, last in itertools.combinations(group, 2):
            for metric, uncertainty in (
                ("c_o2", "u_capacity"),
                ("lambda_anchor", "u_lambda"),
                ("steam_capacity_h2", "u_steam_capacity"),
                ("recoverability_pct", "u_recoverability_pp"),
                ("utilization_pct", "u_utilization_h2_upper_max_cov_pp"),
                ("spinel_oxygen_per_cation", "u_spinel_oxygen_per_cation"),
            ):
                change = last[metric] - first[metric]
                extreme_u = first[uncertainty] + last[uncertainty]
                rows.append(dict(
                    first=first["condition"], last=last["condition"],
                    metric=metric, change=change,
                    upper_std_uncertainty=extreme_u,
                    abs_change_over_upper_u=abs(change) / extreme_u,
                ))
    return rows


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    sfr = args.data_dir / "experimental/sfr"
    inputs = sfr / "kinetic_modeling/inputs"
    analysis_inputs = sfr / "water_splitting_revision/analysis_inputs"
    calphad = args.data_dir / "calphad"
    read_sample = reactor_reader(args.data_dir)
    joint = joint_yields(args.data_dir)
    joint_map = {row["composition"]: row for row in joint}
    write_csv(output_dir / "joint_1100c_h2.csv", joint)
    contrib = load_table(calphad, "03_oxygen_capacity",
                         "taskc_capacity_contributions_with_path_components.csv", "T_C")
    inventory = load_table(calphad, "04_hydrogen_production",
                           "taskd_reduction_path.csv", "TWS_C")
    packets = {row["condition"].removesuffix("_800C"): row
               for row in read(inputs / "packet_states_800c.csv")}
    selections = {row["condition"]: row for row in
                  read(analysis_inputs / "direct_capacity_selection.csv")}
    uncertainty = {row["condition"]: float(row["u_combined_umol_g"])
                   for row in read(analysis_inputs / "hydrogen_yield_uncertainty.csv")}
    output, features = [], []
    for row in read(inputs / "conditions.csv"):
        name = row["condition"]
        sample = selections[name]
        point = float(row["x_fe"]), int(row["temperature_C"])
        source = (sample["sample_folder"], sample["run"], int(sample["feature_count"]),
                  float(sample["capacity_umol_g"]))
        vals, details = direct_capacity(read_sample, name, source)
        h_u = uncertainty[name]
        upper = joint_map[row["composition"]]["u_upper_scenario"] if point[1] == 1100 else h_u
        propagate(row, vals, contrib[point], packets[name.rsplit("_", 1)[0]],
                  inventory[point], h_u, upper)
        output.append(vals)
        features.extend(details)
    write_csv(output_dir / "direct_and_propagated.csv", output)
    write_csv(output_dir / "direct_feature_comparison.csv", features)
    write_csv(output_dir / "composition_contrasts.csv", composition_contrasts(output))


if __name__ == "__main__":
    main()
