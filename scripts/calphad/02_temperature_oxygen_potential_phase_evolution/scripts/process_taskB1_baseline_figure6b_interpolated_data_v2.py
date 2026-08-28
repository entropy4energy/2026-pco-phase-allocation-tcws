#!/usr/bin/env python3
"""Process Task B1 baseline repeated One-Axis output into a regular temperature-log10(pO2) matrix."""

from pathlib import Path
import re
import math
import numpy as np
import pandas as pd

input_path = Path("taskb1_baseline_log_po2.xlsx")

raw_long_csv_path = Path("taskb1_baseline_Figure6b_processed_raw_points_v2.csv")
grouped_csv_path = Path("taskb1_baseline_Figure6b_grouped_curves_v2.csv")
interp_long_csv_path = Path("taskb1_baseline_Figure6b_interpolated_long_v2.csv")
overlay_csv_path = Path("taskb1_baseline_Figure6b_overlay_points_v2.csv")
origin_xlsx_path = Path("taskb1_baseline_Figure6b_Interpolated_OriginPro2024_v2.xlsx")

t_min, t_max, t_step = 500.0, 1350.0, 5.0
logp_min, logp_max, logp_step = -10.0, -2.0, 0.025

sheet_pat = re.compile(r"_(-?\d+\.\d+)$")

def parse_logp_from_sheet(sheet_name: str) -> float:
    m = sheet_pat.search(sheet_name)
    if not m:
        raise ValueError(f"Could not parse log10(pO2) from worksheet name: {sheet_name}")
    return float(m.group(1))

def get_col(df: pd.DataFrame, name: str) -> pd.Series:
    if name in df.columns:
        return pd.to_numeric(df[name], errors="coerce")
    return pd.Series(np.zeros(len(df)), index=df.index, dtype=float)

def process_one_sheet(path: Path, sheet_name: str):
    logp = parse_logp_from_sheet(sheet_name)
    df = pd.read_excel(path, sheet_name=sheet_name)

    T = pd.to_numeric(df["Temperature [°C]"], errors="coerce")
    halite_g = get_col(df, "Amount of HALITE [g]").fillna(0.0)
    spinel1_g = get_col(df, "Amount of SPINEL [g]").fillna(0.0)
    spinel2_g = get_col(df, "Amount of SPINEL#2 [g]").fillna(0.0)
    halite_mol = get_col(df, "Amount of HALITE [mol]").fillna(0.0)
    spinel1_mol = get_col(df, "Amount of SPINEL [mol]").fillna(0.0)
    spinel2_mol = get_col(df, "Amount of SPINEL#2 [mol]").fillna(0.0)
    O_halite_mol = get_col(df, "Amount of O in HALITE [mol]").fillna(0.0)
    O_spinel1_mol = get_col(df, "Amount of O in SPINEL [mol]").fillna(0.0)
    O_spinel2_mol = get_col(df, "Amount of O in SPINEL#2 [mol]").fillna(0.0)

    raw = pd.DataFrame({
        "sheet_name": sheet_name,
        "log10_pO2_bar": logp,
        "temperature_C": T,
        "halite_g": halite_g,
        "spinel1_g": spinel1_g,
        "spinel2_g": spinel2_g,
        "halite_mol": halite_mol,
        "spinel1_mol": spinel1_mol,
        "spinel2_mol": spinel2_mol,
        "O_halite_mol": O_halite_mol,
        "O_spinel1_mol": O_spinel1_mol,
        "O_spinel2_mol": O_spinel2_mol,
    }).dropna(subset=["temperature_C"]).copy()

    raw["spinel_total_g"] = raw["spinel1_g"] + raw["spinel2_g"]
    raw["spinel_total_mol"] = raw["spinel1_mol"] + raw["spinel2_mol"]
    raw["O_spinel_total_mol"] = raw["O_spinel1_mol"] + raw["O_spinel2_mol"]

    raw["solid_total_g"] = raw["halite_g"] + raw["spinel_total_g"]
    raw["solid_total_mol"] = raw["halite_mol"] + raw["spinel_total_mol"]
    raw["O_total_mol"] = raw["O_halite_mol"] + raw["O_spinel_total_mol"]

    raw["w_SPINEL_solid_pct"] = np.where(
        raw["solid_total_g"] > 0,
        100.0 * raw["spinel_total_g"] / raw["solid_total_g"],
        np.nan,
    )
    raw["w_HALITE_solid_pct"] = np.where(
        raw["solid_total_g"] > 0,
        100.0 * raw["halite_g"] / raw["solid_total_g"],
        np.nan,
    )
    raw["xO_SPINEL_of_solidO_pct"] = np.where(
        raw["O_total_mol"] > 0,
        100.0 * raw["O_spinel_total_mol"] / raw["O_total_mol"],
        np.nan,
    )
    raw["xO_HALITE_of_solidO_pct"] = np.where(
        raw["O_total_mol"] > 0,
        100.0 * raw["O_halite_mol"] / raw["O_total_mol"],
        np.nan,
    )

    grouped = (
        raw.sort_values("temperature_C")
           .groupby("temperature_C", as_index=False)
           .agg({
               "log10_pO2_bar": "first",
               "halite_g": "mean",
               "spinel_total_g": "mean",
               "solid_total_g": "mean",
               "halite_mol": "mean",
               "spinel_total_mol": "mean",
               "solid_total_mol": "mean",
               "O_halite_mol": "mean",
               "O_spinel_total_mol": "mean",
               "O_total_mol": "mean",
               "w_SPINEL_solid_pct": "mean",
               "w_HALITE_solid_pct": "mean",
               "xO_SPINEL_of_solidO_pct": "mean",
               "xO_HALITE_of_solidO_pct": "mean",
           })
    )
    grouped["sheet_name"] = sheet_name
    return raw, grouped

def main():
    xls = pd.ExcelFile(input_path)
    sheet_names = list(xls.sheet_names)

    raw_frames = []
    grouped_frames = []
    curve_meta = []

    for s in sheet_names:
        raw_df, grouped_df = process_one_sheet(input_path, s)
        raw_frames.append(raw_df)
        grouped_frames.append(grouped_df)
        curve_meta.append({
            "sheet_name": s,
            "log10_pO2_bar": parse_logp_from_sheet(s),
            "raw_rows": len(raw_df),
            "grouped_rows": len(grouped_df),
            "duplicate_rows_removed": len(raw_df) - len(grouped_df),
            "temperature_min_C": grouped_df["temperature_C"].min(),
            "temperature_max_C": grouped_df["temperature_C"].max(),
        })

    raw_all = pd.concat(raw_frames, ignore_index=True)
    grouped_all = pd.concat(grouped_frames, ignore_index=True)
    meta_df = pd.DataFrame(curve_meta).sort_values("log10_pO2_bar")

    T_grid = np.arange(t_min, t_max + 0.5 * t_step, t_step)
    logp_original = np.array(sorted(meta_df["log10_pO2_bar"].unique()))
    logp_grid = np.round(np.arange(logp_min, logp_max + 0.5 * logp_step, logp_step), 6)

    # Step A: interpolate along temperature
    curve_interp_frames = []
    for logp in logp_original:
        sub = grouped_all[grouped_all["log10_pO2_bar"] == logp].sort_values("temperature_C")
        xp = sub["temperature_C"].to_numpy()
        out = pd.DataFrame({"temperature_C": T_grid, "log10_pO2_bar": logp})
        for c in [
            "w_SPINEL_solid_pct", "w_HALITE_solid_pct", "xO_SPINEL_of_solidO_pct",
            "xO_HALITE_of_solidO_pct", "spinel_total_g", "halite_g", "solid_total_g",
            "O_spinel_total_mol", "O_halite_mol", "O_total_mol"
        ]:
            out[c] = np.interp(T_grid, xp, sub[c].to_numpy())
        curve_interp_frames.append(out)
    curve_interp_df = pd.concat(curve_interp_frames, ignore_index=True)

    # Step B: interpolate across log10(pO2)
    long_frames = []
    for T in T_grid:
        sub = curve_interp_df[curve_interp_df["temperature_C"] == T].sort_values("log10_pO2_bar")
        xp = sub["log10_pO2_bar"].to_numpy()
        out = pd.DataFrame({"temperature_C": T, "log10_pO2_bar": logp_grid})
        for c in [
            "w_SPINEL_solid_pct", "w_HALITE_solid_pct", "xO_SPINEL_of_solidO_pct",
            "xO_HALITE_of_solidO_pct", "spinel_total_g", "halite_g", "solid_total_g",
            "O_spinel_total_mol", "O_halite_mol", "O_total_mol"
        ]:
            out[c] = np.interp(logp_grid, xp, sub[c].to_numpy())
        long_frames.append(out)

    interp_long = pd.concat(long_frames, ignore_index=True)
    interp_long["pO2_bar"] = 10.0 ** interp_long["log10_pO2_bar"]

    overlay_df = pd.DataFrame([
        {"group": "Reduction", "label": "Reduction", "temperature_C": 1300.0, "log10_pO2_bar": -6.0},
        {"group": "O2_capacity", "label": "Oxidation 800 C", "temperature_C": 800.0, "log10_pO2_bar": math.log10(2e-4)},
        {"group": "O2_capacity", "label": "Oxidation 1100 C", "temperature_C": 1100.0, "log10_pO2_bar": math.log10(2e-4)},
    ])

    raw_all.to_csv(raw_long_csv_path, index=False)
    grouped_all.to_csv(grouped_csv_path, index=False)
    interp_long.to_csv(interp_long_csv_path, index=False)
    overlay_df.to_csv(overlay_csv_path, index=False)

    matrix_spinel = interp_long.pivot(index="temperature_C", columns="log10_pO2_bar", values="w_SPINEL_solid_pct").sort_index(axis=0).sort_index(axis=1)
    matrix_halite = interp_long.pivot(index="temperature_C", columns="log10_pO2_bar", values="w_HALITE_solid_pct").sort_index(axis=0).sort_index(axis=1)

    with pd.ExcelWriter(origin_xlsx_path, engine="openpyxl") as writer:
        meta_df.to_excel(writer, sheet_name="Curve_Metadata", index=False)
        grouped_all.to_excel(writer, sheet_name="Grouped_By_Curve", index=False)
        interp_long.to_excel(writer, sheet_name="Interpolated_Long", index=False)
        matrix_spinel.to_excel(writer, sheet_name="Matrix_SPINEL_wt")
        matrix_halite.to_excel(writer, sheet_name="Matrix_HALITE_wt")
        overlay_df.to_excel(writer, sheet_name="Overlay_Points", index=False)

    print(f"Saved {raw_long_csv_path}")
    print(f"Saved {grouped_csv_path}")
    print(f"Saved {interp_long_csv_path}")
    print(f"Saved {overlay_csv_path}")
    print(f"Saved {origin_xlsx_path}")

if __name__ == "__main__":
    main()
