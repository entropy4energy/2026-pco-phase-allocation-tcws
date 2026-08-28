#!/usr/bin/env python3

from __future__ import annotations

import argparse
import math
import os
import re
from pathlib import Path
from textwrap import dedent

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

# Default experimental values from the manuscript.
EXPERIMENTAL = pd.DataFrame([
    {"variant": "Fe-lean", "xFe": 0.125, "O2_capacity_800_umol_g": 160.0, "O2_capacity_1100_umol_g": 119.1},
    {"variant": "Baseline", "xFe": 0.250, "O2_capacity_800_umol_g": 225.2, "O2_capacity_1100_umol_g": 191.6},
    {"variant": "Fe-rich", "xFe": 0.375, "O2_capacity_800_umol_g": 285.6, "O2_capacity_1100_umol_g": 205.0},
])

VARIANT_XFE = {"Felean": 0.125, "Baseline": 0.250, "Ferich": 0.375}
VARIANT_LABEL = {"Felean": "Fe-lean", "Baseline": "Baseline", "Ferich": "Fe-rich"}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Process Task C O2 capacity Thermo-Calc outputs for Figure 6c.")
    p.add_argument("--red-sweep", default="TaskC_RED_1300_pO2_2E-4_raw.xls")
    p.add_argument("--ox800-sweep", default="TaskC_OX_800_pO2_2E-4_raw.xls")
    p.add_argument("--ox1100-sweep", default="TaskC_OX_1100_pO2_2E-4_raw.xls")
    p.add_argument("--se-dir", default=".", help="Directory containing TaskC_SE_* files")
    p.add_argument("--outdir", default=".")
    p.add_argument("--x-min", type=float, default=0.10)
    p.add_argument("--x-max", type=float, default=0.45)
    p.add_argument("--n-grid", type=int, default=351)
    return p.parse_args()


def find_cols(cols: list[str], pattern: str) -> list[str]:
    return [c for c in cols if re.fullmatch(pattern, c)]


def read_sweep(path: str | Path, state_label: str) -> pd.DataFrame:
    path = Path(path)
    df = pd.read_excel(path)
    cols = df.columns.tolist()

    # The smooth sweep files store the swept composition as Amount of Fe [mol].
    nfe_col = "Amount of Fe [mol]"
    if nfe_col not in cols:
        raise ValueError(f"Could not find '{nfe_col}' in {path}")

    # Sum all SPINEL composition sets and any optional condensed oxide phases if present.
    phase_g_cols = [c for c in cols if re.fullmatch(r"Amount of (?!GAS)([A-Z_]+(?:#\d+)?) \[g\]", c)]
    phase_mol_cols = [c for c in cols if re.fullmatch(r"Amount of (?!GAS)([A-Z_]+(?:#\d+)?) \[mol\]", c)]
    o_phase_g_cols = [c for c in cols if re.fullmatch(r"Amount of O in (?!GAS)([A-Z_]+(?:#\d+)?) \[g\]", c)]
    o_phase_mol_cols = [c for c in cols if re.fullmatch(r"Amount of O in (?!GAS)([A-Z_]+(?:#\d+)?) \[mol\]", c)]

    spinel_g_cols = find_cols(cols, r"Amount of SPINEL(?:#\d+)? \[g\]")
    spinel_mol_cols = find_cols(cols, r"Amount of SPINEL(?:#\d+)? \[mol\]")
    o_spinel_mol_cols = find_cols(cols, r"Amount of O in SPINEL(?:#\d+)? \[mol\]")

    out = pd.DataFrame({
        "state": state_label,
        "NFe": df[nfe_col].astype(float),
        "temperature_C": df.get("Temperature [°C]", np.nan).astype(float),
        "pressure_bar": df.get("Pressure [bar]", np.nan).astype(float),
        "AC_O2_GAS": df.get("Activity of O2 referred to the phase GAS", np.nan).astype(float),
        "halite_g": df.get("Amount of HALITE [g]", 0).fillna(0).astype(float),
        "halite_mol": df.get("Amount of HALITE [mol]", 0).fillna(0).astype(float),
        "nO_halite_mol": df.get("Amount of O in HALITE [mol]", 0).fillna(0).astype(float),
    })

    out["spinel_total_g"] = df[spinel_g_cols].fillna(0).sum(axis=1).astype(float) if spinel_g_cols else 0.0
    out["spinel_total_mol"] = df[spinel_mol_cols].fillna(0).sum(axis=1).astype(float) if spinel_mol_cols else 0.0
    out["nO_spinel_total_mol"] = df[o_spinel_mol_cols].fillna(0).sum(axis=1).astype(float) if o_spinel_mol_cols else 0.0
    out["solid_total_g"] = df[phase_g_cols].fillna(0).sum(axis=1).astype(float) if phase_g_cols else out["halite_g"] + out["spinel_total_g"]
    out["solid_total_mol"] = df[phase_mol_cols].fillna(0).sum(axis=1).astype(float) if phase_mol_cols else out["halite_mol"] + out["spinel_total_mol"]
    out["nO_solid_mol"] = df[o_phase_mol_cols].fillna(0).sum(axis=1).astype(float) if o_phase_mol_cols else out["nO_halite_mol"] + out["nO_spinel_total_mol"]
    out["nO_solid_g"] = df[o_phase_g_cols].fillna(0).sum(axis=1).astype(float) if o_phase_g_cols else np.nan
    out["xFe"] = out["NFe"] / (out["NFe"] + 3.0)
    out["source_file"] = path.name
    out["spinel_sets_present"] = len(spinel_g_cols)

    # Thermo-Calc sometimes includes duplicated or boundary rows. Group by rounded NFe.
    out["NFe_round"] = out["NFe"].round(8)
    grouped = out.groupby("NFe_round", as_index=False).mean(numeric_only=True)
    grouped["state"] = state_label
    grouped["source_file"] = path.name
    grouped["spinel_sets_present"] = len(spinel_g_cols)
    grouped = grouped.sort_values("xFe").reset_index(drop=True)
    return grouped


def read_se(path: str | Path, variant_key: str, state_label: str) -> dict:
    path = Path(path)
    df = pd.read_excel(path, header=None)

    def get(q: str, unit: str | None = None) -> float:
        mask = df[0].astype(str).str.strip().eq(q)
        if unit is not None:
            mask &= df[2].astype(str).str.strip().eq(unit)
        sub = df.loc[mask]
        if len(sub) == 0 or pd.isna(sub.iloc[0, 1]):
            return 0.0
        return float(sub.iloc[0, 1])

    # Condensed oxide phases that may appear in the Single Equilibrium export.
    solid_phases = ["ALPHA_SPINEL", "CORUNDUM", "HALITE", "IONIC_LIQ", "SPINEL", "SPINEL#2", "SPINEL#3"]
    result = {
        "variant": VARIANT_LABEL[variant_key],
        "variant_key": variant_key,
        "xFe": VARIANT_XFE[variant_key],
        "state": state_label,
        "temperature_C": get("Temperature", "[°C]"),
        "pressure_bar": get("Pressure", "[bar]"),
        "AC_O2_GAS": get("Activity of O2 referred to the phase GAS"),
        "source_file": path.name,
    }
    for phase in solid_phases:
        result[f"{phase}_g"] = get(f"Amount of {phase}", "[g]")
        result[f"{phase}_mol"] = get(f"Amount of {phase}", "[mol]")
        result[f"nO_{phase}_mol"] = get(f"Amount of O in {phase}", "[mol]")
    result["solid_total_g"] = sum(result[f"{p}_g"] for p in solid_phases)
    result["solid_total_mol"] = sum(result[f"{p}_mol"] for p in solid_phases)
    result["nO_solid_mol"] = sum(result[f"nO_{p}_mol"] for p in solid_phases)
    result["halite_g"] = result["HALITE_g"]
    result["spinel_total_g"] = result["SPINEL_g"] + result["SPINEL#2_g"] + result["SPINEL#3_g"]
    result["nO_halite_mol"] = result["nO_HALITE_mol"]
    result["nO_spinel_total_mol"] = result["nO_SPINEL_mol"] + result["nO_SPINEL#2_mol"] + result["nO_SPINEL#3_mol"]
    return result


def interp_at(df: pd.DataFrame, xgrid: np.ndarray, col: str) -> np.ndarray:
    d = df.sort_values("xFe")
    return np.interp(xgrid, d["xFe"].to_numpy(), d[col].to_numpy())


def make_pdf_from_text(text: str, out_pdf: str, title: str) -> None:
    lines = text.splitlines()
    pages = []
    chunk = []
    for ln in lines:
        chunk.append(ln)
        if len(chunk) >= 46:
            pages.append("\n".join(chunk))
            chunk = []
    if chunk:
        pages.append("\n".join(chunk))
    with PdfPages(out_pdf) as pdf:
        for i, page in enumerate(pages, start=1):
            fig = plt.figure(figsize=(8.27, 11.69))
            fig.patch.set_facecolor("white")
            plt.axis("off")
            head = title if i == 1 else f"{title} (continued)"
            fig.text(0.5, 0.975, head, ha="center", va="top", fontsize=14, fontweight="bold")
            fig.text(0.06, 0.94, page, ha="left", va="top", fontsize=9.25, family="monospace")
            pdf.savefig(fig, bbox_inches="tight")
            plt.close(fig)


def main() -> None:
    args = parse_args()
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    # Smooth sweep processing.
    red = read_sweep(args.red_sweep, "RED_1300")
    ox800 = read_sweep(args.ox800_sweep, "OX_800")
    ox1100 = read_sweep(args.ox1100_sweep, "OX_1100")

    x_low = max(args.x_min, red["xFe"].min(), ox800["xFe"].min(), ox1100["xFe"].min())
    x_high = min(args.x_max, red["xFe"].max(), ox800["xFe"].max(), ox1100["xFe"].max())
    xgrid = np.linspace(x_low, x_high, args.n_grid)

    smooth = pd.DataFrame({"xFe": xgrid})
    smooth["NFe_equiv"] = 3.0 * smooth["xFe"] / (1.0 - smooth["xFe"])
    smooth["nO_red_1300_mol"] = interp_at(red, xgrid, "nO_solid_mol")
    smooth["nO_ox_800_mol"] = interp_at(ox800, xgrid, "nO_solid_mol")
    smooth["nO_ox_1100_mol"] = interp_at(ox1100, xgrid, "nO_solid_mol")
    smooth["mref_800_g"] = interp_at(ox800, xgrid, "solid_total_g")
    smooth["mref_1100_g"] = interp_at(ox1100, xgrid, "solid_total_g")
    smooth["delta_nO_800_mol"] = smooth["nO_ox_800_mol"] - smooth["nO_red_1300_mol"]
    smooth["delta_nO_1100_mol"] = smooth["nO_ox_1100_mol"] - smooth["nO_red_1300_mol"]
    smooth["O2_capacity_800_umol_g"] = smooth["delta_nO_800_mol"] / (2.0 * smooth["mref_800_g"]) * 1.0e6
    smooth["O2_capacity_1100_umol_g"] = smooth["delta_nO_1100_mol"] / (2.0 * smooth["mref_1100_g"]) * 1.0e6

    # Phase fraction diagnostics from smooth states.
    for prefix, data in [("red", red), ("ox800", ox800), ("ox1100", ox1100)]:
        smooth[f"{prefix}_spinel_wt_pct"] = interp_at(data, xgrid, "spinel_total_g") / interp_at(data, xgrid, "solid_total_g") * 100.0
        smooth[f"{prefix}_halite_wt_pct"] = interp_at(data, xgrid, "halite_g") / interp_at(data, xgrid, "solid_total_g") * 100.0

    # Exact single-equilibrium points.
    se_dir = Path(args.se_dir)
    se_rows = []
    for variant in ["Felean", "Baseline", "Ferich"]:
        files = {
            "RED_1300": se_dir / f"TaskC_SE_{variant}_RED_1300_pO2_2E-4_raw.xls",
            "OX_800": se_dir / f"TaskC_SE_{variant}_OX_800_pO2_2E-4_raw.xls",
            "OX_1100": se_dir / f"TaskC_SE_{variant}_OX_1100_pO2_2E-4_raw.xls",
        }
        for state, path in files.items():
            if not path.exists():
                raise FileNotFoundError(f"Missing required Single Equilibrium file: {path}")
            se_rows.append(read_se(path, variant, state))
    se_states = pd.DataFrame(se_rows)

    exact_rows = []
    for variant_label, sub in se_states.groupby("variant"):
        red_row = sub[sub["state"] == "RED_1300"].iloc[0]
        ox8_row = sub[sub["state"] == "OX_800"].iloc[0]
        ox11_row = sub[sub["state"] == "OX_1100"].iloc[0]
        exact_rows.append({
            "variant": variant_label,
            "xFe": float(red_row["xFe"]),
            "nO_red_1300_mol": float(red_row["nO_solid_mol"]),
            "nO_ox_800_mol": float(ox8_row["nO_solid_mol"]),
            "nO_ox_1100_mol": float(ox11_row["nO_solid_mol"]),
            "mref_800_g": float(ox8_row["solid_total_g"]),
            "mref_1100_g": float(ox11_row["solid_total_g"]),
            "delta_nO_800_mol": float(ox8_row["nO_solid_mol"] - red_row["nO_solid_mol"]),
            "delta_nO_1100_mol": float(ox11_row["nO_solid_mol"] - red_row["nO_solid_mol"]),
            "O2_capacity_800_umol_g": float((ox8_row["nO_solid_mol"] - red_row["nO_solid_mol"]) / (2.0 * ox8_row["solid_total_g"]) * 1.0e6),
            "O2_capacity_1100_umol_g": float((ox11_row["nO_solid_mol"] - red_row["nO_solid_mol"]) / (2.0 * ox11_row["solid_total_g"]) * 1.0e6),
            "red_solid_g": float(red_row["solid_total_g"]),
            "ox800_solid_g": float(ox8_row["solid_total_g"]),
            "ox1100_solid_g": float(ox11_row["solid_total_g"]),
        })
    exact = pd.DataFrame(exact_rows).sort_values("xFe").reset_index(drop=True)
    # Rename calculated capacity columns before attaching experimental values, to keep
    # the output unambiguous and Origin-friendly.
    exact = exact.rename(columns={
        "O2_capacity_800_umol_g": "calc_O2_capacity_800_umol_g",
        "O2_capacity_1100_umol_g": "calc_O2_capacity_1100_umol_g",
    })
    exp_map = EXPERIMENTAL.set_index("variant")
    exact["exp_O2_capacity_800_umol_g"] = exact["variant"].map(exp_map["O2_capacity_800_umol_g"])
    exact["exp_O2_capacity_1100_umol_g"] = exact["variant"].map(exp_map["O2_capacity_1100_umol_g"])
    exact["calc_minus_exp_800_umol_g"] = exact["calc_O2_capacity_800_umol_g"] - exact["exp_O2_capacity_800_umol_g"]
    exact["calc_minus_exp_1100_umol_g"] = exact["calc_O2_capacity_1100_umol_g"] - exact["exp_O2_capacity_1100_umol_g"]

    rmse800 = math.sqrt(np.mean(exact["calc_minus_exp_800_umol_g"] ** 2))
    rmse1100 = math.sqrt(np.mean(exact["calc_minus_exp_1100_umol_g"] ** 2))

    # Long-format plotting table.
    plot_long = pd.concat([
        smooth[["xFe", "O2_capacity_800_umol_g"]].rename(columns={"O2_capacity_800_umol_g": "O2_capacity_umol_g"}).assign(series="Calc smooth 800 C", temperature_C=800, data_type="calculation_smooth"),
        smooth[["xFe", "O2_capacity_1100_umol_g"]].rename(columns={"O2_capacity_1100_umol_g": "O2_capacity_umol_g"}).assign(series="Calc smooth 1100 C", temperature_C=1100, data_type="calculation_smooth"),
        exact[["variant", "xFe", "calc_O2_capacity_800_umol_g"]].rename(columns={"calc_O2_capacity_800_umol_g": "O2_capacity_umol_g"}).assign(series="Calc SE 800 C", temperature_C=800, data_type="calculation_exact"),
        exact[["variant", "xFe", "calc_O2_capacity_1100_umol_g"]].rename(columns={"calc_O2_capacity_1100_umol_g": "O2_capacity_umol_g"}).assign(series="Calc SE 1100 C", temperature_C=1100, data_type="calculation_exact"),
        EXPERIMENTAL[["variant", "xFe", "O2_capacity_800_umol_g"]].rename(columns={"O2_capacity_800_umol_g": "O2_capacity_umol_g"}).assign(series="Experiment 800 C", temperature_C=800, data_type="experiment"),
        EXPERIMENTAL[["variant", "xFe", "O2_capacity_1100_umol_g"]].rename(columns={"O2_capacity_1100_umol_g": "O2_capacity_umol_g"}).assign(series="Experiment 1100 C", temperature_C=1100, data_type="experiment"),
    ], ignore_index=True)

    # Write CSVs.
    smooth_csv = outdir / "TaskC_Figure6c_smooth_capacity_curves.csv"
    exact_csv = outdir / "TaskC_Figure6c_exact_SE_points.csv"
    se_states_csv = outdir / "TaskC_Figure6c_exact_SE_state_data.csv"
    plot_long_csv = outdir / "TaskC_Figure6c_plot_long.csv"
    red_csv = outdir / "TaskC_Figure6c_processed_RED_1300.csv"
    ox800_csv = outdir / "TaskC_Figure6c_processed_OX_800.csv"
    ox1100_csv = outdir / "TaskC_Figure6c_processed_OX_1100.csv"

    smooth.to_csv(smooth_csv, index=False)
    exact.to_csv(exact_csv, index=False)
    se_states.to_csv(se_states_csv, index=False)
    plot_long.to_csv(plot_long_csv, index=False)
    red.to_csv(red_csv, index=False)
    ox800.to_csv(ox800_csv, index=False)
    ox1100.to_csv(ox1100_csv, index=False)



if __name__ == "__main__":
    main()
