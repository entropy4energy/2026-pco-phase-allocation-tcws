#!/usr/bin/env python3

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Plot Task D PRSA insight figures.")
    p.add_argument("--datadir", default=".", help="Directory containing prepared CSV files")
    p.add_argument("--outdir", default="TaskD_insight_figures", help="Output directory")
    p.add_argument("--dpi", type=int, default=300)
    return p.parse_args()


def auto_value(text: str) -> Any:
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        return text


def load_csv(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return [{k: auto_value(v) for k, v in row.items()} for row in csv.DictReader(f)]


def save(fig: Any, outdir: Path, stem: str, dpi: int) -> None:
    fig.tight_layout()
    fig.savefig(outdir / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(outdir / f"{stem}.png", dpi=dpi, bbox_inches="tight")
    plt.close(fig)


def rows_for(rows: list[dict[str, Any]], **criteria: Any) -> list[dict[str, Any]]:
    result = []
    for r in rows:
        ok = True
        for k, v in criteria.items():
            if isinstance(v, float):
                ok &= abs(float(r[k]) - v) < 1e-8
            else:
                ok &= r[k] == v
        if ok:
            result.append(r)
    return result


def sorted_xy(rows: list[dict[str, Any]], ykey: str) -> tuple[np.ndarray, np.ndarray]:
    rows = sorted(rows, key=lambda r: float(r["xFe"]))
    return np.array([float(r["xFe"]) for r in rows]), np.array([float(r[ykey]) for r in rows])


def plot_stage_funnel(stage: list[dict[str, Any]], exp: list[dict[str, Any]], T: int, outdir: Path, dpi: int) -> None:
    rows = rows_for(stage, TWS_C=float(T))
    x, y_inv = sorted_xy(rows, "Y_inventory_umol_g")
    _, y_inf = sorted_xy(rows, "Y_infinity_umol_g")
    _, y_final = sorted_xy(rows, "Y_H2_final_umol_g")

    fig, ax = plt.subplots(figsize=(7.2, 5.3))
    ax.plot(x, y_inv, marker="o", label="Reduction-created O-vacancy inventory")
    ax.plot(x, y_inf, marker="s", linestyle="--", label="H$_2$O/H$_2$-recoverable thermodynamic inventory")
    ax.plot(x, y_final, marker="^", linewidth=2.0, label="60 min PRSA H$_2$ yield")
    e = sorted(rows_for(exp, TWS_C=float(T)), key=lambda r: float(r["xFe"]))
    ax.scatter([float(r["xFe"]) for r in e], [float(r["Y_H2_exp_umol_g"]) for r in e], marker="D", s=55, label="Experiment")
    ax.set_xlabel("Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel(r"H$_2$-equivalent oxygen inventory ($\mu$mol g$^{-1}$)")
    ax.set_title(f"Thermodynamic-to-finite-time H$_2$ inventory, {T} °C")
    ax.set_xlim(0.095, 0.405)
    ax.set_ylim(bottom=0)
    ax.legend(fontsize=8)
    save(fig, outdir, f"H2_stage_funnel_{T}C", dpi)


def plot_temperature_compensation(rows: list[dict[str, Any]], outdir: Path, dpi: int) -> None:
    rows = sorted(rows, key=lambda r: float(r["xFe"]))
    x = np.array([float(r["xFe"]) for r in rows])
    thermo = np.array([float(r["thermodynamic_term_1100_minus_800_umol_g"]) for r in rows])
    access = np.array([float(r["accessibility_term_1100_minus_800_umol_g"]) for r in rows])
    net = np.array([float(r["net_1100_minus_800_umol_g"]) for r in rows])

    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    ax.axhline(0, linewidth=0.8)
    ax.plot(x, thermo, marker="o", label="Thermodynamic penalty at 1100 °C")
    ax.plot(x, access, marker="s", label="Finite-time accessibility gain at 1100 °C")
    ax.plot(x, net, marker="^", linewidth=2.0, label="$Y_{1100}-Y_{800}$")
    # Mark the zero crossing by linear interpolation if present.
    for i in range(len(x) - 1):
        if net[i] == 0 or net[i] * net[i + 1] < 0:
            xc = x[i] + (0 - net[i]) * (x[i + 1] - x[i]) / (net[i + 1] - net[i])
            ax.axvline(xc, linestyle=":", linewidth=1.0)
            ax.text(xc + 0.004, 0.04 * max(access), rf"crossover $x_{{Fe}}\approx{xc:.3f}$", rotation=90, va="bottom", fontsize=8)
            break
    ax.set_xlabel("Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel(r"Contribution to $Y_{1100}-Y_{800}$ ($\mu$mol H$_2$ g$^{-1}$)")
    ax.set_title("Why temperature changes the finite-time H$_2$ yield")
    ax.set_xlim(0.095, 0.405)
    ax.legend(fontsize=8)
    save(fig, outdir, "temperature_compensation", dpi)


def plot_opposing_accessibilities(stage: list[dict[str, Any]], outdir: Path, dpi: int) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    for T, marker in [(800, "o"), (1100, "s")]:
        rows = rows_for(stage, TWS_C=float(T))
        x, lam = sorted_xy(rows, "lambda_R")
        _, eta = sorted_xy(rows, "eta_60min")
        ax.plot(x, lam, marker=marker, label=f"Metastable reduction-path fraction, {T} °C cycle")
        ax.plot(x, eta, marker=marker, linestyle="--", label=f"60 min steam accessibility, {T} °C")
    ax.set_xlabel("Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel("Dimensionless accessibility")
    ax.set_ylim(0, 1)
    ax.set_xlim(0.095, 0.405)
    ax.set_title("Opposing composition trends in reduction and steam accessibility")
    ax.legend(fontsize=8)
    save(fig, outdir, "reduction_vs_steam_accessibility", dpi)


def plot_phase_resolved(rows: list[dict[str, Any]], T: int, quantity: str, stem: str, title: str, ylabel: str, outdir: Path, dpi: int) -> None:
    h = sorted(rows_for(rows, TWS_C=float(T), source_phase="HALITE"), key=lambda r: float(r["xFe"]))
    s = sorted(rows_for(rows, TWS_C=float(T), source_phase="SPINEL"), key=lambda r: float(r["xFe"]))
    x = np.array([float(r["xFe"]) for r in h])
    yh = np.array([float(r[quantity]) for r in h])
    ys = np.array([float(r[quantity]) for r in s])

    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    ax.stackplot(x, yh, ys, labels=["HALITE-source packet", "SPINEL-source packet"], alpha=0.75)
    ax.plot(x, yh + ys, linewidth=1.6, label="Total")
    ax.set_xlabel("Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.set_xlim(0.095, 0.405)
    ax.set_ylim(bottom=0)
    ax.legend(fontsize=8)
    save(fig, outdir, stem, dpi)


def plot_dimensionless_gates(stage: list[dict[str, Any]], outdir: Path, dpi: int) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    for T, marker in [(800, "o"), (1100, "s")]:
        rows = rows_for(stage, TWS_C=float(T))
        x, g = sorted_xy(rows, "g_thermo")
        _, eta = sorted_xy(rows, "eta_60min")
        _, total = sorted_xy(rows, "total_inventory_utilization")
        ax.plot(x, g, marker=marker, label=f"H$_2$O/H$_2$ thermodynamic gate, {T} °C")
        ax.plot(x, eta, marker=marker, linestyle="--", label=f"60 min accessibility, {T} °C")
        ax.plot(x, total, marker=marker, linestyle=":", label=f"Overall inventory utilization, {T} °C")
    ax.set_xlabel("Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel("Fraction of upstream inventory")
    ax.set_ylim(0, 1)
    ax.set_xlim(0.095, 0.405)
    ax.set_title("Three-stage gating of thermochemical H$_2$ production")
    ax.legend(fontsize=7.5)
    save(fig, outdir, "dimensionless_gates", dpi)


def plot_reduction_path(rows: list[dict[str, Any]], T: int, outdir: Path, dpi: int) -> None:
    rr = sorted(rows_for(rows, TWS_C=float(T)), key=lambda r: float(r["xFe"]))
    x = np.array([float(r["xFe"]) for r in rr])
    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    for key, label, ls, marker in [
        ("SPINEL_O_A_per_cat", "As-fabricated SPINEL packet", "-", "o"),
        ("SPINEL_O_RED_PCLE_per_cat", "PCLE reduced endpoint", "--", "s"),
        ("SPINEL_O_RED_HALITE_endmember_per_cat", "HALITE-like reduced endmember", ":", "^"),
        ("SPINEL_O_RED_effective_per_cat", "Effective reduced state", "-.", "D"),
    ]:
        ax.plot(x, [float(r[key]) for r in rr], linestyle=ls, marker=marker, label=label)
    ax.set_xlabel("Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel("O per SPINEL-source packet cation (mol mol$^{-1}$)")
    ax.set_title(f"Reaction-path construction of the reduced SPINEL reservoir, {T} °C cycle")
    ax.set_xlim(0.095, 0.405)
    ax.legend(fontsize=8)
    save(fig, outdir, f"reduction_path_oxygen_{T}C", dpi)


def plot_active_reservoir(rows: list[dict[str, Any]], outdir: Path, dpi: int) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    # Total SPINEL packet amount is the same for both temperatures; plot once.
    base = sorted(rows_for(rows, TWS_C=800.0), key=lambda r: float(r["xFe"]))
    x = np.array([float(r["xFe"]) for r in base])
    ax.plot(x, [float(r["SPINEL_ncat_A_mol"]) for r in base], marker="o", linewidth=2.0, label="Total SPINEL-source reservoir")
    for T, marker in [(800, "s"), (1100, "^")]:
        rr = sorted(rows_for(rows, TWS_C=float(T)), key=lambda r: float(r["xFe"]))
        ax.plot(x, [float(r["active_HALITE_like_SPINEL_ncat_mol"]) for r in rr], marker=marker, linestyle="--", label=f"HALITE-like active SPINEL reservoir, {T} °C cycle")
    ax.set_xlabel("Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel("Packet cation amount on the 1 mol nominal-cation basis")
    ax.set_title("Reservoir growth versus deep-reduction accessibility")
    ax.set_xlim(0.095, 0.405)
    ax.set_ylim(bottom=0)
    ax.legend(fontsize=8)
    save(fig, outdir, "active_SPINEL_reservoir", dpi)


def plot_pH2_heatmap(rows: list[dict[str, Any]], T: int, outdir: Path, dpi: int) -> None:
    rr = rows_for(rows, TWS_C=float(T))
    xvals = sorted({float(r["xFe"]) for r in rr})
    yvals = sorted({float(r["log10_pH2_round"]) for r in rr})
    mapping = {(float(r["xFe"]), float(r["log10_pH2_round"])): float(r["Y_infinity_umol_g"]) for r in rr}
    Z = np.array([[mapping[(x, y)] for x in xvals] for y in yvals])
    X, Y = np.meshgrid(np.array(xvals), np.array(yvals))

    fig, ax = plt.subplots(figsize=(7.2, 5.3))
    pcm = ax.pcolormesh(X, Y, Z, shading="auto")
    levels = np.linspace(float(np.nanmin(Z)), float(np.nanmax(Z)), 7)[1:-1]
    if len(levels) > 0:
        cs = ax.contour(X, Y, Z, levels=levels, linewidths=0.6)
        ax.clabel(cs, inline=True, fontsize=7, fmt="%.0f")
    cbar = fig.colorbar(pcm, ax=ax, pad=0.02)
    cbar.set_label(r"Thermodynamic/cycle-consistent H$_2$ capacity ($\mu$mol g$^{-1}$)")
    ax.set_xlabel("Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel(r"log$_{10}(p_{H_2}/\mathrm{bar})$")
    ax.set_title(f"Product-H$_2$ back-pressure map, {T} °C")
    ax.set_xlim(min(xvals), max(xvals))
    ax.set_ylim(min(yvals), max(yvals))
    save(fig, outdir, f"pH2_equilibrium_map_{T}C", dpi)


def plot_pH2_tolerance(rows: list[dict[str, Any]], outdir: Path, dpi: int) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    for T, marker in [(800, "o"), (1100, "s")]:
        rr = sorted(rows_for(rows, TWS_C=float(T)), key=lambda r: float(r["xFe"]))
        x = np.array([float(r["xFe"]) for r in rr])
        ax.plot(x, [float(r["half_capacity_log10_pH2_bar"]) for r in rr], marker=marker, label=f"50% capacity pressure, {T} °C")
        ax.plot(x, [float(r["positive_capacity_limit_log10_pH2_bar"]) for r in rr], marker=marker, linestyle="--", label=f"Positive-capacity limit, {T} °C")
    ax.set_xlabel("Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel(r"log$_{10}(p_{H_2}/\mathrm{bar})$")
    ax.set_title("Thermodynamic tolerance to product-H$_2$ back pressure")
    ax.set_xlim(0.095, 0.405)
    ax.legend(fontsize=8)
    save(fig, outdir, "pH2_backpressure_tolerance", dpi)


def plot_packet_gate(rows: list[dict[str, Any]], T: int, outdir: Path, dpi: int) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    for phase, marker in [("HALITE", "o"), ("SPINEL", "s")]:
        rr = sorted(rows_for(rows, TWS_C=float(T), source_phase=phase), key=lambda r: float(r["xFe"]))
        ax.plot([float(r["xFe"]) for r in rr], [float(r["thermodynamic_recovery_fraction"]) for r in rr], marker=marker, label=f"{phase}-source packet")
    ax.set_xlabel("Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel("Steam-equilibrium recovery fraction of reduction inventory")
    ax.set_ylim(0, 1)
    ax.set_xlim(0.095, 0.405)
    ax.set_title(f"Packet-specific H$_2$O/H$_2$ thermodynamic gate, {T} °C")
    ax.legend(fontsize=8)
    save(fig, outdir, f"packet_thermodynamic_recovery_{T}C", dpi)


def main() -> None:
    args = parse_args()
    datadir = Path(args.datadir)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    stage = load_csv(datadir / "taskd_stage_funnel.csv")
    packet = load_csv(datadir / "taskd_packet_phase_contributions.csv")
    reduction = load_csv(datadir / "taskd_reduction_path.csv")
    tempcomp = load_csv(datadir / "taskd_temperature_compensation.csv")
    pH2 = load_csv(datadir / "taskd_ph2_sensitivity.csv")
    thresholds = load_csv(datadir / "taskd_ph2_thresholds.csv")
    exp = load_csv(datadir / "taskd_experiment_points.csv")

    for T in (800, 1100):
        plot_stage_funnel(stage, exp, T, outdir, args.dpi)
        plot_phase_resolved(
            packet, T,
            "Y_steam_eq_contribution_umol_g",
            f"phase_resolved_steam_capacity_{T}C",
            f"Packet-resolved equilibrium H$_2$ capacity, {T} °C",
            r"Thermodynamic H$_2$ capacity ($\mu$mol g$^{-1}$)",
            outdir, args.dpi,
        )
        plot_phase_resolved(
            packet, T,
            "Y_inventory_contribution_umol_g",
            f"reduction_inventory_phase_contributions_{T}C",
            f"Packet-resolved reduction-created oxygen inventory, {T} °C cycle",
            r"H$_2$-equivalent oxygen-vacancy inventory ($\mu$mol g$^{-1}$)",
            outdir, args.dpi,
        )
        plot_reduction_path(reduction, T, outdir, args.dpi)
        plot_pH2_heatmap(pH2, T, outdir, args.dpi)
        plot_packet_gate(packet, T, outdir, args.dpi)

    plot_temperature_compensation(tempcomp, outdir, args.dpi)
    plot_opposing_accessibilities(stage, outdir, args.dpi)
    plot_dimensionless_gates(stage, outdir, args.dpi)
    plot_active_reservoir(reduction, outdir, args.dpi)
    plot_pH2_tolerance(thresholds, outdir, args.dpi)

    print(f"Saved figures to {outdir}")


if __name__ == "___":
    main()
