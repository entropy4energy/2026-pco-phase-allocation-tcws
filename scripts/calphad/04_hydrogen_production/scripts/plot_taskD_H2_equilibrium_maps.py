#!/usr/bin/env python3
"""
Create separate H2 equilibrium maps at 800 and 1100 °C.

Input:
    taskd_h2_equilibrium_maps_interpolated_long.csv

Outputs:
    H2_equilibrium_map_800C.png
    H2_equilibrium_map_800C.pdf
    H2_equilibrium_map_1100C.png
    H2_equilibrium_map_1100C.pdf
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


def read_interpolated_data(path: Path):
    rows = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {
            "xFe",
            "TWS_C",
            "log10_pH2_bar",
            "Y_infinity_umol_g_interpolated",
        }
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Missing required columns: {sorted(missing)}")

        for row in reader:
            rows.append(
                {
                    "xFe": float(row["xFe"]),
                    "TWS_C": int(float(row["TWS_C"])),
                    "log10_pH2_bar": float(row["log10_pH2_bar"]),
                    "Y_infinity": float(row["Y_infinity_umol_g_interpolated"]),
                }
            )
    if not rows:
        raise ValueError("The input CSV contains no data rows.")
    return rows


def build_matrix(rows, temperature):
    selected = [row for row in rows if row["TWS_C"] == temperature]
    if not selected:
        raise ValueError(f"No rows found for {temperature} °C.")

    x_values = sorted({row["xFe"] for row in selected})
    logp_values = sorted({row["log10_pH2_bar"] for row in selected})

    lookup = {
        (row["log10_pH2_bar"], row["xFe"]): row["Y_infinity"]
        for row in selected
    }

    z = np.empty((len(logp_values), len(x_values)), dtype=float)
    for i, logp in enumerate(logp_values):
        for j, x in enumerate(x_values):
            try:
                z[i, j] = lookup[(logp, x)]
            except KeyError as exc:
                raise ValueError(
                    f"Missing rectangular-grid value at xFe={x}, log10(pH2/bar)={logp}"
                ) from exc

    return np.array(x_values), np.array(logp_values), z


def plot_map(x_values, logp_values, z, temperature, outdir, zmax, level_step, dpi):
    levels = np.arange(0.0, zmax + level_step * 0.5, level_step)

    fig, ax = plt.subplots(figsize=(7.2, 5.6))
    filled = ax.contourf(x_values, logp_values, z, levels=levels)
    ax.contour(x_values, logp_values, z, levels=levels)
    ax.axhline(-5.0, linestyle="--", linewidth=1.2)

    colorbar = fig.colorbar(filled, ax=ax)
    colorbar.set_label(
        r"Cycle-consistent thermodynamic H$_2$ upper bound "
        r"($\mu$mol H$_2$ g$^{-1}$)"
    )

    ax.set_xlabel(r"Nominal Fe fraction, $x_{\mathrm{Fe}}$")
    ax.set_ylabel(r"$\log_{10}(p_{\mathrm{H_2}}/\mathrm{bar})$")
    ax.set_title(f"H$_2$ equilibrium map at {temperature} °C")
    ax.set_xlim(float(x_values.min()), float(x_values.max()))
    ax.set_ylim(float(logp_values.min()), float(logp_values.max()))

    fig.tight_layout()
    png_path = outdir / f"H2_equilibrium_map_{temperature}C.png"
    pdf_path = outdir / f"H2_equilibrium_map_{temperature}C.pdf"
    fig.savefig(png_path, dpi=dpi, bbox_inches="tight")
    fig.savefig(pdf_path, bbox_inches="tight")
    plt.close(fig)
    return png_path, pdf_path


def main():
    parser = argparse.ArgumentParser(
        description="Plot separate 800 and 1100 °C H2 equilibrium maps."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("taskd_h2_equilibrium_maps_interpolated_long.csv"),
        help="Interpolated long-format CSV.",
    )
    parser.add_argument(
        "--outdir",
        type=Path,
        default=Path("."),
        help="Output directory.",
    )
    parser.add_argument(
        "--level-step",
        type=float,
        default=100.0,
        help="Contour interval in µmol H2 g^-1.",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="PNG resolution.",
    )
    args = parser.parse_args()

    if args.level_step <= 0:
        raise ValueError("--level-step must be positive.")

    args.outdir.mkdir(parents=True, exist_ok=True)
    rows = read_interpolated_data(args.input)
    global_max = max(row["Y_infinity"] for row in rows)
    zmax = math.ceil(global_max / args.level_step) * args.level_step

    for temperature in (800, 1100):
        x_values, logp_values, z = build_matrix(rows, temperature)
        png_path, pdf_path = plot_map(
            x_values=x_values,
            logp_values=logp_values,
            z=z,
            temperature=temperature,
            outdir=args.outdir,
            zmax=zmax,
            level_step=args.level_step,
            dpi=args.dpi,
        )
        print(f"Created {png_path}")
        print(f"Created {pdf_path}")


if __name__ == "__main__":
    main()
