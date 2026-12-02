"""Verify the applied 1100 °C hydrogen background corrections."""

from argparse import ArgumentParser
from math import hypot, sqrt
from pathlib import Path

import numpy as np

from reactor_data import integrate, reactor_reader, read_csv, write_csv


def trace_integrals(read_sample, row):
    mass = float(row["sample_mass_g"])
    factor = mass * 0.0224  # standard mL per (micromol/g) of yield
    run = read_sample(row["source_folder"])[row["source_run"]]
    gross, net = [run[row[k]] for k in ("gross_feature", "net_feature")]
    a, b = gross["set"], net["set"]
    t = np.asarray(a["time"])
    np.testing.assert_allclose(t, b["time"], rtol=0, atol=1e-8)
    np.testing.assert_equal(a["BYPASS"], b["BYPASS"])
    steam = t[np.flatnonzero(np.asarray(a["BYPASS"]) > 0.5)[0]]
    volumes = []
    for column, unit_factor in (
        ("H2_denoise_corr_sccm", 1 / 60),
        ("H2_denoise_corr_umolgs", factor),
    ):
        signal = np.asarray(a[column]) - b[column]
        volumes.append(integrate(t, signal, steam, steam + 3600) * unit_factor)
    assert abs(volumes[0] - volumes[1]) < 1e-10
    raw_total = gross["anmeta"]["area_sccm"][0]
    net_total = net["anmeta"]["area_sccm"][0]
    raw_umol_g = gross["anmeta"]["area_umolgs"][0]
    net_umol_g = net["anmeta"]["area_umolgs"][0]
    # Historical saved feature totals in the two channels differ slightly.
    assert abs(raw_umol_g * factor - raw_total) < 0.002
    assert abs(net_umol_g * factor - net_total) < 0.002
    return (volumes[0], (raw_umol_g - net_umol_g) * factor,
            raw_total - net_total, net_umol_g, factor)


def calculate(data_dir):
    sfr = data_dir / "experimental/sfr"
    inputs = sfr / "water_splitting_revision/analysis_inputs"
    fits = {row["composition"]: row for row in read_csv(inputs / "background_fit_volumes.csv")}
    reported = {row["condition"]: row for row in read_csv(inputs / "hydrogen_yield_uncertainty.csv")}
    read_sample = reactor_reader(data_dir)
    rows = []
    for row in read_csv(sfr / "kinetic_modeling/inputs/conditions.csv"):
        if row["temperature_C"] != "1100":
            continue
        name = row["composition"]
        valve, feature, _, net_yield, factor = trace_integrals(read_sample, row)
        central, first, second = (float(fits[name][field])
                                  for field in ("central_ml", "fit_1_ml", "fit_2_ml"))
        assert round(feature, 3) == central
        u_base = max(abs(first - central), abs(second - central)) / sqrt(3)
        u_inst = 0.0136 * central
        u_total = hypot(u_base, u_inst)
        summary = reported[row["condition"]]
        assert round(net_yield, 1) == float(summary["h2_umol_g"])
        rows.append(dict(
            specimen=name, valve_removed_ml=valve, feature_removed_ml=feature,
            u_base_ml=u_base, u_inst_ml=u_inst, u_total_ml=u_total,
            s11_yield_umol_g=float(summary["h2_umol_g"]),
            s11_u_total_umol_g=float(summary["u_combined_umol_g"]),
            fit_1_ml=first, fit_2_ml=second, central_ml=central,
            u_base_converted_umol_g=u_base / factor,
            s11_u_base_umol_g=float(summary["u_baseline_umol_g"]),
            s11_u_instrument_umol_g=float(summary["u_calibration_umol_g"]),
        ))
    return rows


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    fields = ("specimen", "valve_removed_ml", "feature_removed_ml",
              "u_base_ml", "u_inst_ml", "u_total_ml",
              "s11_yield_umol_g", "s11_u_total_umol_g")
    write_csv(args.output_dir / "verify_1100c_background.csv",
              [{field: row[field] for field in fields} for row in calculate(args.data_dir)])


if __name__ == "__main__":
    main()
