#!/usr/bin/env python3

from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from artifact_tool import Blob, SpreadsheetFile, Workbook


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Prepare Task D PRSA insight data.")
    p.add_argument("--input", default="taskd_phase_resolved_source_allocation_13x_final_model.xlsx", help="Input Task D PRSA workbook")
    p.add_argument("--outdir", default=".", help="Output directory")
    p.add_argument("--main-logpH2", type=float, default=-5.0, help="Main log10(pH2/bar) used in Figure 6d")
    return p.parse_args()


def rows_from_sheet(wb: Any, sheet_name: str, cell_range: str) -> list[dict[str, Any]]:
    values = wb.worksheets.get_item(sheet_name).get_range(cell_range).values
    header = [str(v) for v in values[0]]
    rows: list[dict[str, Any]] = []
    for row in values[1:]:
        if not any(v is not None for v in row):
            continue
        rows.append(dict(zip(header, row)))
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"No rows to write: {path}")
    fields = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def sort_rows(rows: Iterable[dict[str, Any]], *keys: str) -> list[dict[str, Any]]:
    return sorted(rows, key=lambda r: tuple(r[k] for k in keys))


def safe_div(a: float, b: float) -> float:
    return a / b if abs(b) > 1e-30 else float("nan")


def main() -> None:
    args = parse_args()
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    inpath = Path(args.input)

    wb = SpreadsheetFile.import_xlsx(Blob.load(str(inpath)))

    d0 = rows_from_sheet(wb, "D0_C2_Packets", "A1:AA27")
    d1 = rows_from_sheet(wb, "D1_PCLE_Reduction", "A1:AQ27")
    d2 = rows_from_sheet(wb, "D2_HALITE_Endmember", "A1:AQ14")
    d3 = rows_from_sheet(wb, "D3_Effective_Reduction", "A1:R27")
    d4 = rows_from_sheet(wb, "D4_Steam_Equilibrium_Long", "A1:O2172")
    d5 = rows_from_sheet(wb, "D5_Thermo_Inventory_Long", "A1:T1106")
    d7 = rows_from_sheet(wb, "D7_Final_13x", "A1:Y27")
    exp = rows_from_sheet(wb, "Experiment_Anchors", "A1:C7")
    eta_anchors = rows_from_sheet(wb, "D6_Eta_Anchors", "A1:F7")
    eta_fits = rows_from_sheet(wb, "D6_Eta_Fits", "A1:E3")

    # Maps from the C2 packet definitions.
    ncat = {(float(r["xFe"]), str(r["source_phase"])): float(r["ncat_A_mol"]) for r in d0}
    o_asfab = {(float(r["xFe"]), str(r["source_phase"])): float(r["O_per_cat_mol"]) for r in d0}
    spinel_fraction = {float(r["xFe"]): float(r["ncat_A_mol"]) for r in d0 if r["source_phase"] == "SPINEL"}
    halite_fraction = {float(r["xFe"]): float(r["ncat_A_mol"]) for r in d0 if r["source_phase"] == "HALITE"}

    d3_map = {(float(r["xFe"]), int(r["TWS_C"])): r for r in d3}
    d7_map = {(float(r["xFe"]), int(r["TWS_C"])): r for r in d7}

    # 1) Stage funnel and dimensionless gates.
    stage_funnel: list[dict[str, Any]] = []
    for r in d7:
        y_inv = float(r["Y_inventory_umol_g"])
        y_inf = float(r["Y_infinity_umol_g"])
        y_final = float(r["Y_H2_final_umol_g"])
        stage_funnel.append({
            "xFe": float(r["xFe"]),
            "TWS_C": int(r["TWS_C"]),
            "Y_inventory_umol_g": y_inv,
            "Y_steam_eq_umol_g": float(r["Y_steam_eq_umol_g"]),
            "Y_infinity_umol_g": y_inf,
            "Y_H2_final_umol_g": y_final,
            "g_thermo": safe_div(y_inf, y_inv),
            "eta_60min": float(r["eta_fit_clipped"]),
            "total_inventory_utilization": safe_div(y_final, y_inv),
            "lambda_R": float(r["lambda_R"]),
            "log10_pH2_bar": float(r["log10_pH2_bar"]),
            "pH2_bar": float(r["pH2_bar"]),
            "pH2O_bar": float(r["pH2O_bar"]),
        })
    stage_funnel = sort_rows(stage_funnel, "TWS_C", "xFe")

    # 2) Packet-resolved reduction and steam contributions at the main pH2.
    d4_main = [
        r for r in d4
        if abs(float(r["log10_pH2_round"]) - args.main_logpH2) < 1e-8
    ]
    packet_contrib: list[dict[str, Any]] = []
    for r in d4_main:
        x = float(r["xFe"])
        T = int(r["TWS_C"])
        phase = str(r["source_phase"])
        d3r = d3_map[(x, T)]
        mref = float(d3r["mref_g"])
        if phase == "HALITE":
            nO_red = float(d3r["HALITE_nO_RED_eff_per_cat"])
        else:
            nO_red = float(d3r["SPINEL_nO_RED_eff_per_cat"])
        nO_steam = float(r["nO_steam_mol_per_mol_cations"])
        packet_amount = ncat[(x, phase)]
        O_A = o_asfab[(x, phase)]
        delta_inventory = max(0.0, O_A - nO_red)
        delta_steam = max(0.0, nO_steam - nO_red)
        Y_inventory = packet_amount * delta_inventory / mref * 1e6
        Y_steam = packet_amount * delta_steam / mref * 1e6
        eta = float(d7_map[(x, T)]["eta_fit_clipped"])
        packet_contrib.append({
            "xFe": x,
            "TWS_C": T,
            "source_phase": phase,
            "ncat_A_mol": packet_amount,
            "O_A_per_cat": O_A,
            "O_RED_effective_per_cat": nO_red,
            "O_steam_per_cat": nO_steam,
            "deltaO_inventory_per_cat": delta_inventory,
            "deltaO_steam_per_cat": delta_steam,
            "Y_inventory_contribution_umol_g": Y_inventory,
            "Y_steam_eq_contribution_umol_g": Y_steam,
            "thermodynamic_recovery_fraction": safe_div(Y_steam, Y_inventory),
            "eta_60min": eta,
            "Y_final_contribution_umol_g": eta * Y_steam,
        })
    packet_contrib = sort_rows(packet_contrib, "TWS_C", "xFe", "source_phase")

    # 3) Reduction-path descriptors.
    reduction_path: list[dict[str, Any]] = []
    for r in d3:
        x = float(r["xFe"])
        T = int(r["TWS_C"])
        nS = float(r["SPINEL_ncat_A_mol"])
        lam = float(r["lambda_R"])
        reduction_path.append({
            "xFe": x,
            "TWS_C": T,
            "SPINEL_ncat_A_mol": nS,
            "lambda_R": lam,
            "active_HALITE_like_SPINEL_ncat_mol": nS * lam,
            "inactive_PCLE_SPINEL_ncat_mol": nS * (1.0 - lam),
            "SPINEL_O_A_per_cat": o_asfab[(x, "SPINEL")],
            "SPINEL_O_RED_PCLE_per_cat": float(r["SPINEL_nO_RED_PCLE_per_cat"]),
            "SPINEL_O_RED_HALITE_endmember_per_cat": float(r["SPINEL_nO_RED_HALITE_per_cat"]),
            "SPINEL_O_RED_effective_per_cat": float(r["SPINEL_nO_RED_eff_per_cat"]),
            "HALITE_O_RED_PCLE_per_cat": float(r["HALITE_nO_RED_PCLE_per_cat"]),
            "Y_inventory_umol_g": float(r["Y_inventory_umol_g"]),
        })
    reduction_path = sort_rows(reduction_path, "TWS_C", "xFe")

    # 4) Exact temperature compensation decomposition.
    temperature_compensation: list[dict[str, Any]] = []
    x_values = sorted({float(r["xFe"]) for r in d7})
    for x in x_values:
        r8 = d7_map[(x, 800)]
        r11 = d7_map[(x, 1100)]
        y8 = float(r8["Y_H2_final_umol_g"])
        y11 = float(r11["Y_H2_final_umol_g"])
        inf8 = float(r8["Y_infinity_umol_g"])
        inf11 = float(r11["Y_infinity_umol_g"])
        eta8 = float(r8["eta_fit_clipped"])
        eta11 = float(r11["eta_fit_clipped"])
        thermodynamic_penalty = eta8 * (inf11 - inf8)
        accessibility_gain = inf11 * (eta11 - eta8)
        temperature_compensation.append({
            "xFe": x,
            "Y_final_800_umol_g": y8,
            "Y_final_1100_umol_g": y11,
            "thermodynamic_term_1100_minus_800_umol_g": thermodynamic_penalty,
            "accessibility_term_1100_minus_800_umol_g": accessibility_gain,
            "net_1100_minus_800_umol_g": y11 - y8,
            "decomposition_sum_check_umol_g": thermodynamic_penalty + accessibility_gain,
        })

    # 5) Standard-grid pH2 sensitivity (exclude Thermo-Calc boundary rows).
    pH2_sensitivity: list[dict[str, Any]] = []
    for r in d5:
        lp_round = float(r["log10_pH2_round"])
        if abs(lp_round * 8.0 - round(lp_round * 8.0)) > 1e-7:
            continue
        y_inv = float(r["Y_inventory_umol_g"])
        y_inf = float(r["Y_infinity_umol_g"])
        pH2_sensitivity.append({
            "xFe": float(r["xFe"]),
            "TWS_C": int(r["TWS_C"]),
            "log10_pH2_bar": float(r["log10_pH2_bar"]),
            "log10_pH2_round": lp_round,
            "pH2_bar": float(r["pH2_bar"]),
            "Y_inventory_umol_g": y_inv,
            "Y_infinity_umol_g": y_inf,
            "g_thermo": safe_div(y_inf, y_inv),
        })
    pH2_sensitivity = sort_rows(pH2_sensitivity, "TWS_C", "xFe", "log10_pH2_bar")

    # 6) Back-pressure tolerance metrics.
    thresholds: list[dict[str, Any]] = []
    grouped: dict[tuple[float, int], list[dict[str, Any]]] = defaultdict(list)
    for r in pH2_sensitivity:
        grouped[(r["xFe"], r["TWS_C"])].append(r)
    for (x, T), rows in grouped.items():
        rows = sorted(rows, key=lambda rr: rr["log10_pH2_bar"])
        y_low = rows[0]["Y_infinity_umol_g"]
        positive = [rr["log10_pH2_bar"] for rr in rows if rr["Y_infinity_umol_g"] > 1e-8]
        half = [rr["log10_pH2_bar"] for rr in rows if rr["Y_infinity_umol_g"] >= 0.5 * y_low]
        thresholds.append({
            "xFe": x,
            "TWS_C": T,
            "Y_at_lowest_pH2_umol_g": y_low,
            "half_capacity_log10_pH2_bar": max(half) if half else float("nan"),
            "positive_capacity_limit_log10_pH2_bar": max(positive) if positive else float("nan"),
        })
    thresholds = sort_rows(thresholds, "TWS_C", "xFe")

    # Save CSVs.
    tables = {
        "taskd_stage_funnel.csv": stage_funnel,
        "taskd_packet_phase_contributions.csv": packet_contrib,
        "taskd_reduction_path.csv": reduction_path,
        "taskd_temperature_compensation.csv": temperature_compensation,
        "taskd_ph2_sensitivity.csv": pH2_sensitivity,
        "taskd_ph2_thresholds.csv": thresholds,
        "taskd_experiment_points.csv": exp,
        "taskd_eta_anchors.csv": eta_anchors,
        "taskd_eta_fits.csv": eta_fits,
    }
    for filename, rows in tables.items():
        write_csv(outdir / filename, rows)

    # Create an Origin-friendly workbook using artifact_tool.
    out_wb = Workbook.create()
    instructions = out_wb.worksheets.add("Instructions")
    instructions.get_range("A1:B12").values = [
        ["Task D PRSA insight data", "Derived from taskd_phase_resolved_source_allocation_13x_final_model.xlsx"],
        ["Main pH2", f"log10(pH2/bar) = {args.main_logpH2:g}"],
        ["Stage_Funnel", "Reduction inventory, H2O/H2 thermodynamic gate, and 60 min final yield"],
        ["Packet_Contributions", "HALITE- and SPINEL-source contributions to vacancy inventory and steam recovery"],
        ["Reduction_Path", "PCLE, HALITE-like endmember, effective reduced state, and active SPINEL reservoir"],
        ["Temperature_Decomp", "Exact decomposition of Y1100-Y800 into thermodynamic and accessibility terms"],
        ["pH2_Sensitivity", "Standard 0.125-decade grid; Thermo-Calc phase-boundary rows excluded"],
        ["pH2_Thresholds", "Half-capacity and positive-capacity product-H2 pressure limits"],
        ["Experiment", "Existing manuscript H2-yield anchors"],
        ["Important", "Y_infinity is a thermodynamic/cycle-consistent upper bound; eta_60min is experiment-constrained"],
        ["Important", "Packet contributions are calculated from condensed-phase oxygen changes; GAS oxygen is excluded"],
        ["Units", "Capacities: micromol H2 per gram; packet oxygen: mol O per mol packet cations"],
    ]

    def add_sheet(name: str, rows: list[dict[str, Any]]) -> None:
        sh = out_wb.worksheets.add(name)
        headers = list(rows[0].keys())
        matrix = [headers] + [[r.get(h) for h in headers] for r in rows]
        sh.get_range_by_indexes(0, 0, len(matrix), len(headers)).values = matrix
        header_range = sh.get_range_by_indexes(0, 0, 1, len(headers))
        header_range.format = {
            "fill": "#1F4E78",
            "font": {"bold": True, "color": "#FFFFFF"},
            "horizontal_alignment": "center",
            "vertical_alignment": "center",
            "wrap_text": True,
        }
        sh.freeze_panes.freeze_rows(1)
        sh.get_range_by_indexes(0, 0, min(len(matrix), 200), len(headers)).format.autofit_columns()
        for c in range(len(headers)):
            col = sh.get_range_by_indexes(0, c, len(matrix), 1)
            if headers[c] in {"xFe", "lambda_R", "eta_60min", "g_thermo", "total_inventory_utilization", "thermodynamic_recovery_fraction"}:
                col.format.number_format = "0.000000"
            elif "umol_g" in headers[c]:
                col.format.number_format = "0.000"
            elif "log10" in headers[c]:
                col.format.number_format = "0.000"
            elif "mol" in headers[c] or "per_cat" in headers[c]:
                col.format.number_format = "0.000000000"

    add_sheet("Stage_Funnel", stage_funnel)
    add_sheet("Packet_Contributions", packet_contrib)
    add_sheet("Reduction_Path", reduction_path)
    add_sheet("Temperature_Decomp", temperature_compensation)
    add_sheet("pH2_Sensitivity", pH2_sensitivity)
    add_sheet("pH2_Thresholds", thresholds)
    add_sheet("Experiment", exp)
    add_sheet("Eta_Anchors", eta_anchors)
    add_sheet("Eta_Fits", eta_fits)

    out_xlsx = outdir / "TaskD_insight_plot_data.xlsx"
    SpreadsheetFile.export_xlsx(out_wb).save(str(out_xlsx))

    # Compact verification.
    print(out_wb.inspect({
        "kind": "table",
        "range": "Stage_Funnel!A1:L8",
        "include": "values,formulas",
        "table_max_rows": 8,
        "table_max_cols": 12,
    }).ndjson)
    print(out_wb.inspect({
        "kind": "match",
        "search_term": "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
        "options": {"use_regex": True, "max_results": 50},
        "summary": "final formula error scan",
    }).ndjson)

    print(f"Prepared {len(tables)} CSV files and {out_xlsx}")


if __name__ == "__main__":
    main()
