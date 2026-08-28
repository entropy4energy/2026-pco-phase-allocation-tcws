#!/usr/bin/env python3

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any, Dict, Iterable, List

from artifact_tool import Blob, SpreadsheetFile


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument('--c2', default='c2_13x_packet_definitions.xlsx')
    p.add_argument('--stageef', default='taskc_local_equilibrium_c5_lambda_results.xlsx')
    p.add_argument('--stageg', default='Figure6c_Final_13x_Model.xlsx')
    p.add_argument('--outdir', default='.')
    return p.parse_args()


def read_rows(path: str, sheet_name: str, cell_range: str, header_row_index: int = 0) -> List[Dict[str, Any]]:
    wb = SpreadsheetFile.import_xlsx(Blob.load(path))
    sheet = wb.worksheets.get_item(sheet_name)
    values = sheet.get_range(cell_range).values
    header = values[header_row_index]
    rows: List[Dict[str, Any]] = []
    for raw in values[header_row_index + 1:]:
        if raw is None or all(v is None for v in raw):
            continue
        row = {str(header[i]): raw[i] for i in range(min(len(header), len(raw))) if header[i] is not None}
        if row:
            rows.append(row)
    return rows


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: Iterable[str] | None = None) -> None:
    if not rows:
        raise ValueError(f'No rows to write: {path}')
    fields = list(fieldnames) if fieldnames else list(rows[0].keys())
    with path.open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def f(v: Any) -> float:
    return float(v)


def main() -> None:
    args = parse_args()
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    packet_rows = read_rows(args.c2, 'Packet_Definitions', 'A1:Y27', 0)
    contribution_rows = read_rows(args.stageef, 'Packet_Contributions', 'A3:P55', 0)
    anchor_rows = read_rows(args.stageg, 'Lambda_Anchor_Fit', 'A3:J9', 0)
    final_rows = read_rows(args.stageg, 'Final_13x_Model', 'A3:O16', 0)
    fit_rows = read_rows(args.stageg, 'Lambda_Fits', 'A3:E5', 0)
    experiment_rows = read_rows(args.stageef, 'Experiment_Anchors', 'A3:D9', 0)

    # Packet-level summary, grouped by xFe and source phase.
    packet_by_x: Dict[float, Dict[str, Dict[str, Any]]] = {}
    for row in packet_rows:
        x = f(row['xFe'])
        phase = str(row['source_phase'])
        packet_by_x.setdefault(x, {})[phase] = row

    packet_summary: List[Dict[str, Any]] = []
    for x in sorted(packet_by_x):
        phases = packet_by_x[x]
        h = phases['HALITE']
        s = phases['SPINEL']
        mref = f(h['mass_A_g']) + f(s['mass_A_g'])
        total_fe = f(h['nFe_A_mol']) + f(s['nFe_A_mol'])
        zfe_h = f(h['zFe'])
        zfe_s = f(s['zFe'])
        lever = (x - zfe_h) / (zfe_s - zfe_h)
        packet_summary.append({
            'xFe': x,
            'ncat_HALITE': f(h['ncat_A_mol']),
            'ncat_SPINEL': f(s['ncat_A_mol']),
            'mass_HALITE_g': f(h['mass_A_g']),
            'mass_SPINEL_g': f(s['mass_A_g']),
            'mref_g': mref,
            'HALITE_wt_pct': 100.0 * f(h['mass_A_g']) / mref,
            'SPINEL_wt_pct': 100.0 * f(s['mass_A_g']) / mref,
            'zFe_HALITE': zfe_h,
            'zMg_HALITE': f(h['zMg']),
            'zCo_HALITE': f(h['zCo']),
            'zNi_HALITE': f(h['zNi']),
            'zFe_SPINEL': zfe_s,
            'zMg_SPINEL': f(s['zMg']),
            'zCo_SPINEL': f(s['zCo']),
            'zNi_SPINEL': f(s['zNi']),
            'nFe_HALITE_mol': f(h['nFe_A_mol']),
            'nFe_SPINEL_mol': f(s['nFe_A_mol']),
            'Fe_fraction_in_SPINEL': f(s['nFe_A_mol']) / total_fe,
            'SPINEL_ncat_lever_rule': lever,
            'lever_rule_residual': f(s['ncat_A_mol']) - lever,
        })

    final_by_x: Dict[float, Dict[str, Any]] = {f(r['xFe']): r for r in final_rows}

    capacity_summary: List[Dict[str, Any]] = []
    for x in sorted(final_by_x):
        r = final_by_x[x]
        c_p800 = f(r['C_PCLE_800_umol_g'])
        c_c5800 = f(r['C_C5_800_umol_g'])
        c_f800 = f(r['C_Final_800_value'])
        c_p1100 = f(r['C_PCLE_1100_umol_g'])
        c_c51100 = f(r['C_C5_1100_umol_g'])
        c_f1100 = f(r['C_Final_1100_value'])
        mref = f(r['mref_g'])
        lam800 = f(r['lambda_800_value'])
        lam1100 = f(r['lambda_1100_value'])
        ncat_s = next(v['ncat_SPINEL'] for v in packet_summary if v['xFe'] == x)
        delta_nO_800 = 2.0 * mref * c_f800 / 1.0e6
        delta_nO_1100 = 2.0 * mref * c_f1100 / 1.0e6
        capacity_summary.append({
            'xFe': x,
            'mref_g': mref,
            'PCLE_800': c_p800,
            'C5_800': c_c5800,
            'Final_800': c_f800,
            'lambda_800': lam800,
            'PCLE_1100': c_p1100,
            'C5_1100': c_c51100,
            'Final_1100': c_f1100,
            'lambda_1100': lam1100,
            'metastable_reserve_gap': c_c5800 - c_p800,
            'temperature_advantage_final': c_f800 - c_f1100,
            'temperature_advantage_PCLE': c_p800 - c_p1100,
            'active_SPINEL_inventory_800': ncat_s * lam800,
            'active_SPINEL_inventory_1100': ncat_s * lam1100,
            'delta_nO_final_800_mol': delta_nO_800,
            'delta_nO_final_1100_mol': delta_nO_1100,
            'Fe_equiv_valence_swing_800': 2.0 * delta_nO_800 / x,
            'Fe_equiv_valence_swing_1100': 2.0 * delta_nO_1100 / x,
            'region': r['region'],
        })

    # Experimental points.
    experiments: List[Dict[str, Any]] = []
    for r in experiment_rows:
        experiments.append({
            'xFe': f(r['xFe']),
            'T_C': int(f(r['T_C'])),
            'Experiment_O2_capacity_umol_g': f(r['Experimental_O2_capacity_umol_g']),
            'source': r['source'],
        })

    # Packet contributions and intrinsic swings.
    lam_lookup = {(r['xFe'], 800): r['lambda_800'] for r in capacity_summary}
    lam_lookup.update({(r['xFe'], 1100): r['lambda_1100'] for r in capacity_summary})
    contrib_by_key: Dict[tuple[float, int], Dict[str, Dict[str, Any]]] = {}
    for r in contribution_rows:
        key = (f(r['xFe']), int(f(r['T_C'])))
        contrib_by_key.setdefault(key, {})[str(r['source_phase'])] = r

    contribution_summary: List[Dict[str, Any]] = []
    oxygen_swing: List[Dict[str, Any]] = []
    for (x, temp), phases in sorted(contrib_by_key.items()):
        h = phases['HALITE']
        s = phases['SPINEL']
        lam = lam_lookup[(x, temp)]
        h_pcle = f(h['capacity_contribution_PCLE_umol_g'])
        s_pcle = f(s['capacity_contribution_PCLE_umol_g'])
        s_c5 = f(s['capacity_contribution_C5_only_umol_g'])
        s_final = s_pcle + lam * (s_c5 - s_pcle)
        contribution_summary.append({
            'xFe': x,
            'T_C': temp,
            'HALITE_contribution_final': h_pcle,
            'SPINEL_contribution_PCLE': s_pcle,
            'SPINEL_contribution_C5': s_c5,
            'SPINEL_contribution_final': s_final,
            'Total_final_from_contributions': h_pcle + s_final,
            'SPINEL_fraction_of_final_capacity': s_final / (h_pcle + s_final),
        })
        delta_h = f(h['nO_OX_PCLE_per_mol_cat']) - f(h['nO_RED_PCLE_per_mol_cat'])
        delta_s_pcle = f(s['nO_OX_PCLE_per_mol_cat']) - f(s['nO_RED_PCLE_per_mol_cat'])
        delta_s_c5 = f(s['nO_OX_PCLE_per_mol_cat']) - f(s['nO_RED_C5_per_mol_cat_used'])
        delta_s_final = delta_s_pcle + lam * (delta_s_c5 - delta_s_pcle)
        oxygen_swing.append({
            'xFe': x,
            'T_C': temp,
            'deltaO_HALITE_PCLE_mol_per_mol_cat': delta_h,
            'deltaO_SPINEL_PCLE_mol_per_mol_cat': delta_s_pcle,
            'deltaO_SPINEL_C5_mol_per_mol_cat': delta_s_c5,
            'deltaO_SPINEL_final_mol_per_mol_cat': delta_s_final,
        })

    lambda_anchors: List[Dict[str, Any]] = []
    for r in anchor_rows:
        lambda_anchors.append({
            'T_C': int(f(r['T_C'])),
            'xFe': f(r['xFe']),
            'lambda_anchor': f(r['lambda_anchor']),
            'lambda_single_linear_fit': f(r['lambda_single_linear_fit']),
            'lambda_residual_anchor_minus_fit': f(r['lambda_residual_anchor_minus_fit']),
            'Experimental_O2_capacity_umol_g': f(r['Experimental_O2_capacity_umol_g']),
        })

    lambda_fits: List[Dict[str, Any]] = []
    for r in fit_rows:
        lambda_fits.append({
            'T_C': int(f(r['T_C'])),
            'intercept_a': f(r['intercept_a']),
            'slope_b': f(r['slope_b']),
            'method': r['method'],
        })

    write_csv(outdir / 'taskc_packet_summary.csv', packet_summary)
    write_csv(outdir / 'taskc_capacity_summary.csv', capacity_summary)
    write_csv(outdir / 'taskc_capacity_contributions.csv', contribution_summary)
    write_csv(outdir / 'taskc_intrinsic_oxygen_swing.csv', oxygen_swing)
    write_csv(outdir / 'taskc_lambda_anchors.csv', lambda_anchors)
    write_csv(outdir / 'taskc_lambda_fits.csv', lambda_fits)
    write_csv(outdir / 'taskc_experiment_points.csv', experiments)



if __name__ == '__main__':
    main()
