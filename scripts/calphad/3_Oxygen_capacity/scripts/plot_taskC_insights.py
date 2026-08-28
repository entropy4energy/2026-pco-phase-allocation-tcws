#!/usr/bin/env python3

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Dict, List

import matplotlib.pyplot as plt
import numpy as np


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument('--datadir', default='.')
    p.add_argument('--outdir', default='TaskC_insight_figures')
    p.add_argument('--dpi', type=int, default=300)
    return p.parse_args()


def read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def fv(row: Dict[str, str], key: str) -> float:
    return float(row[key])


def save(fig: plt.Figure, outdir: Path, stem: str, dpi: int) -> None:
    fig.tight_layout()
    fig.savefig(outdir / f'{stem}.pdf', bbox_inches='tight')
    fig.savefig(outdir / f'{stem}.png', dpi=dpi, bbox_inches='tight')
    plt.close(fig)


def capacity_envelope(capacity, experiment, temp: int, outdir: Path, dpi: int) -> None:
    rows = sorted(capacity, key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in rows])
    pcle = np.array([fv(r, f'PCLE_{temp}') for r in rows])
    c5 = np.array([fv(r, f'C5_{temp}') for r in rows])
    final = np.array([fv(r, f'Final_{temp}') for r in rows])
    exp = sorted([r for r in experiment if int(float(r['T_C'])) == temp], key=lambda r: fv(r, 'xFe'))

    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    ax.fill_between(x, pcle, c5, alpha=0.18, label='Thermodynamic reaction-path envelope')
    ax.plot(x, pcle, linestyle='--', marker='o', markersize=3.5, label='PCLE lower branch')
    ax.plot(x, c5, linestyle=':', marker='s', markersize=3.5, label='C5 complete-reduction endmember')
    ax.plot(x, final, linestyle='-', marker='D', markersize=4, label='Partial metastable-path model')
    ax.scatter([fv(r, 'xFe') for r in exp], [fv(r, 'Experiment_O2_capacity_umol_g') for r in exp],
               marker='x', s=55, linewidths=1.6, label='Experiment')
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel(r'O$_2$ capacity ($\mu$mol O$_2$ g$^{-1}$)')
    ax.set_title(f'Reaction-path O$_2$-capacity envelope at {temp} °C')
    ax.set_xlim(x.min(), x.max())
    ax.legend(frameon=False)
    save(fig, outdir, f'reaction_path_capacity_{temp}C', dpi)


def reservoir_accessibility(packet, capacity, outdir: Path, dpi: int) -> None:
    p = {fv(r, 'xFe'): r for r in packet}
    c = sorted(capacity, key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in c])
    total_s = np.array([fv(p[xi], 'ncat_SPINEL') for xi in x])
    active800 = np.array([fv(r, 'active_SPINEL_inventory_800') for r in c])
    active1100 = np.array([fv(r, 'active_SPINEL_inventory_1100') for r in c])

    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    ax.plot(x, total_s, marker='o', label='Total SPINEL-source reservoir')
    ax.plot(x, active800, marker='s', label='Accessible reservoir at 800 °C')
    ax.plot(x, active1100, marker='D', label='Accessible reservoir at 1100 °C')
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel('SPINEL-source cation inventory (mol per 1 mol total cations)')
    ax.set_title('Reservoir-size versus accessibility trade-off')
    ax.legend(frameon=False)
    save(fig, outdir, 'reservoir_accessibility_tradeoff', dpi)


def lambda_accessibility(capacity, anchors, fits, outdir: Path, dpi: int) -> None:
    rows = sorted(capacity, key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in rows])
    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    for temp, marker in [(800, 'o'), (1100, 's')]:
        y = np.array([fv(r, f'lambda_{temp}') for r in rows])
        ax.plot(x, y, marker=marker, label=f'Linear accessibility model, {temp} °C')
        arows = sorted([r for r in anchors if int(float(r['T_C'])) == temp], key=lambda r: fv(r, 'xFe'))
        ax.scatter([fv(r, 'xFe') for r in arows], [fv(r, 'lambda_anchor') for r in arows],
                   marker='x', s=50, linewidths=1.5, label=f'Experimental anchors, {temp} °C')
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel(r'Effective reaction-path accessibility, $\lambda_{\mathrm{eff}}$')
    ax.set_ylim(0, 1)
    ax.set_title('Composition dependence of metastable-path accessibility')
    ax.legend(frameon=False)
    save(fig, outdir, 'lambda_accessibility', dpi)


def contribution_plot(contrib, temp: int, outdir: Path, dpi: int) -> None:
    rows = sorted([r for r in contrib if int(float(r['T_C'])) == temp], key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in rows])
    h = np.array([fv(r, 'HALITE_contribution_final') for r in rows])
    s = np.array([fv(r, 'SPINEL_contribution_final') for r in rows])
    total = h + s

    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    ax.stackplot(x, h, s, labels=['HALITE-source contribution', 'SPINEL-source contribution'], alpha=0.75)
    ax.plot(x, total, linewidth=1.5, label='Total modeled capacity')
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel(r'O$_2$ capacity contribution ($\mu$mol O$_2$ g$^{-1}$)')
    ax.set_title(f'Phase-resolved O$_2$-capacity contributions at {temp} °C')
    ax.legend(frameon=False)
    save(fig, outdir, f'phase_resolved_capacity_{temp}C', dpi)


def local_fe_partition(packet, outdir: Path, dpi: int) -> None:
    rows = sorted(packet, key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in rows])
    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    ax.plot(x, [fv(r, 'zFe_HALITE') for r in rows], marker='o', label='Local Fe fraction in HALITE packet')
    ax.plot(x, [fv(r, 'zFe_SPINEL') for r in rows], marker='s', label='Local Fe fraction in SPINEL packet')
    ax.plot(x, [fv(r, 'Fe_fraction_in_SPINEL') for r in rows], marker='D', label='Fraction of total Fe hosted in SPINEL packet')
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel('Fraction')
    ax.set_ylim(0, 1.05)
    ax.set_title('Compositionally buffered packet chemistry and Fe partitioning')
    ax.legend(frameon=False)
    save(fig, outdir, 'local_Fe_partitioning', dpi)


def full_packet_composition(packet, phase: str, outdir: Path, dpi: int) -> None:
    rows = sorted(packet, key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in rows])
    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    for element, marker in [('Fe', 'o'), ('Mg', 's'), ('Co', 'D'), ('Ni', '^')]:
        ax.plot(x, [fv(r, f'z{element}_{phase}') for r in rows], marker=marker, label=element)
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel('Local cation fraction')
    ax.set_ylim(0, 0.7)
    ax.set_title(f'Local cation composition of the {phase} source packet')
    ax.legend(frameon=False)
    save(fig, outdir, f'{phase}_packet_local_composition', dpi)


def fe_inventory(packet, outdir: Path, dpi: int) -> None:
    rows = sorted(packet, key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in rows])
    fs = np.array([fv(r, 'Fe_fraction_in_SPINEL') for r in rows])
    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    ax.plot(x, fs, marker='o', label='Fe in SPINEL-source packet')
    ax.plot(x, 1.0 - fs, marker='s', label='Fe in HALITE-source packet')
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel('Fraction of total Fe inventory')
    ax.set_ylim(0, 1.05)
    ax.set_title('Redistribution of the total Fe inventory between source packets')
    ax.legend(frameon=False)
    save(fig, outdir, 'Fe_inventory_distribution', dpi)


def oxygen_swing_plot(swing, temp: int, outdir: Path, dpi: int) -> None:
    rows = sorted([r for r in swing if int(float(r['T_C'])) == temp], key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in rows])
    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    ax.plot(x, [fv(r, 'deltaO_HALITE_PCLE_mol_per_mol_cat') for r in rows], marker='o', label='HALITE packet, PCLE')
    ax.plot(x, [fv(r, 'deltaO_SPINEL_PCLE_mol_per_mol_cat') for r in rows], marker='s', label='SPINEL packet, PCLE')
    ax.plot(x, [fv(r, 'deltaO_SPINEL_final_mol_per_mol_cat') for r in rows], marker='D', label='SPINEL packet, effective pathway')
    ax.plot(x, [fv(r, 'deltaO_SPINEL_C5_mol_per_mol_cat') for r in rows], marker='^', linestyle=':', label='SPINEL packet, C5 endmember')
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel(r'Oxygen swing (mol O per mol packet cations)')
    ax.set_title(f'Intrinsic packet oxygen swing at {temp} °C')
    ax.legend(frameon=False)
    save(fig, outdir, f'intrinsic_oxygen_swing_{temp}C', dpi)


def metastable_reserve(capacity, outdir: Path, dpi: int) -> None:
    rows = sorted(capacity, key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in rows])
    gap = np.array([fv(r, 'metastable_reserve_gap') for r in rows])
    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    ax.plot(x, gap, marker='o')
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel(r'Latent metastable reserve, $C_{\mathrm{C5}}-C_{\mathrm{PCLE}}$ ($\mu$mol O$_2$ g$^{-1}$)')
    ax.set_title('Growth of the latent metastable reduction reserve')
    save(fig, outdir, 'metastable_reduction_reserve', dpi)


def fe_valence(capacity, outdir: Path, dpi: int) -> None:
    rows = sorted(capacity, key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in rows])
    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    ax.plot(x, [fv(r, 'Fe_equiv_valence_swing_800') for r in rows], marker='o', label='800 °C')
    ax.plot(x, [fv(r, 'Fe_equiv_valence_swing_1100') for r in rows], marker='s', label='1100 °C')
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel(r'Fe-equivalent valence swing, $\Delta v_{\mathrm{Fe}}^{\mathrm{eq}}$')
    ax.set_title('Per-Fe redox utilization decreases as the reservoir grows')
    ax.legend(frameon=False)
    save(fig, outdir, 'Fe_equivalent_valence_swing', dpi)


def temp_advantage(capacity, outdir: Path, dpi: int) -> None:
    rows = sorted(capacity, key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in rows])
    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    ax.plot(x, [fv(r, 'temperature_advantage_PCLE') for r in rows], marker='o', label='PCLE temperature advantage')
    ax.plot(x, [fv(r, 'temperature_advantage_final') for r in rows], marker='s', label='Final-model temperature advantage')
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel(r'$C_{800}-C_{1100}$ ($\mu$mol O$_2$ g$^{-1}$)')
    ax.set_title('Amplification of the low-temperature capacity advantage')
    ax.legend(frameon=False)
    save(fig, outdir, 'temperature_advantage', dpi)


def lever_rule(packet, outdir: Path, dpi: int) -> None:
    rows = sorted(packet, key=lambda r: fv(r, 'xFe'))
    x = np.array([fv(r, 'xFe') for r in rows])
    actual = np.array([fv(r, 'ncat_SPINEL') for r in rows])
    predicted = np.array([fv(r, 'SPINEL_ncat_lever_rule') for r in rows])
    fig, ax = plt.subplots(figsize=(6.7, 5.0))
    ax.plot(x, actual, marker='o', label='Thermo-Calc packet fraction')
    ax.plot(x, predicted, linestyle='--', marker='s', label='Lever-rule reconstruction')
    ax.set_xlabel(r'Nominal Fe cation fraction, $x_{\mathrm{Fe}}$')
    ax.set_ylabel('SPINEL-source cation fraction')
    ax.set_title('Two-packet lever-rule control of phase partitioning')
    ax.legend(frameon=False)
    save(fig, outdir, 'SPINEL_lever_rule', dpi)


def main() -> None:
    args = parse_args()
    datadir = Path(args.datadir)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    packet = read_csv(datadir / 'taskC_packet_summary.csv')
    capacity = read_csv(datadir / 'taskC_capacity_summary.csv')
    contrib = read_csv(datadir / 'taskC_capacity_contributions.csv')
    swing = read_csv(datadir / 'taskC_intrinsic_oxygen_swing.csv')
    anchors = read_csv(datadir / 'taskC_lambda_anchors.csv')
    fits = read_csv(datadir / 'taskC_lambda_fits.csv')
    experiment = read_csv(datadir / 'taskC_experiment_points.csv')

    capacity_envelope(capacity, experiment, 800, outdir, args.dpi)
    capacity_envelope(capacity, experiment, 1100, outdir, args.dpi)
    reservoir_accessibility(packet, capacity, outdir, args.dpi)
    lambda_accessibility(capacity, anchors, fits, outdir, args.dpi)
    contribution_plot(contrib, 800, outdir, args.dpi)
    contribution_plot(contrib, 1100, outdir, args.dpi)
    local_fe_partition(packet, outdir, args.dpi)
    full_packet_composition(packet, 'HALITE', outdir, args.dpi)
    full_packet_composition(packet, 'SPINEL', outdir, args.dpi)
    fe_inventory(packet, outdir, args.dpi)
    oxygen_swing_plot(swing, 800, outdir, args.dpi)
    oxygen_swing_plot(swing, 1100, outdir, args.dpi)
    metastable_reserve(capacity, outdir, args.dpi)
    fe_valence(capacity, outdir, args.dpi)
    temp_advantage(capacity, outdir, args.dpi)
    lever_rule(packet, outdir, args.dpi)

    print(f'Generated figures in {outdir}')


if __name__ == '___':
    main()
