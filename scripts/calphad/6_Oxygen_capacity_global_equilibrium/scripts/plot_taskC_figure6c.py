#!/usr/bin/env python3

from __future__ import annotations

import argparse
from pathlib import Path
from textwrap import dedent

import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Plot Figure 6c O2 capacity curves and points.")
    p.add_argument("--smooth-data", default="TaskC_Figure6c_smooth_capacity_curves.csv")
    p.add_argument("--exact-data", default="TaskC_Figure6c_exact_SE_points.csv")
    p.add_argument("--out-pdf", default="Figure6c_O2_capacity.pdf")
    p.add_argument("--out-png", default="Figure6c_O2_capacity.png")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    smooth = pd.read_csv(args.smooth_data)
    exact = pd.read_csv(args.exact_data)

    fig, ax = plt.subplots(figsize=(6.9, 5.0))

    color_800 = "#C2410C"  # warm orange-red
    color_1100 = "#1D4ED8"  # blue

    ax.plot(smooth["xFe"], smooth["O2_capacity_800_umol_g"], color=color_800, lw=2.2,
            label="Calculation, 800 °C")
    ax.plot(smooth["xFe"], smooth["O2_capacity_1100_umol_g"], color=color_1100, lw=2.2,
            label="Calculation, 1100 °C")

    ax.scatter(exact["xFe"], exact["calc_O2_capacity_800_umol_g"], marker="s", s=52,
               facecolor="white", edgecolor=color_800, linewidth=1.4, zorder=4,
               label="Exact SE, 800 °C")
    ax.scatter(exact["xFe"], exact["calc_O2_capacity_1100_umol_g"], marker="s", s=52,
               facecolor="white", edgecolor=color_1100, linewidth=1.4, zorder=4,
               label="Exact SE, 1100 °C")

    ax.scatter(exact["xFe"], exact["exp_O2_capacity_800_umol_g"], marker="o", s=64,
               facecolor=color_800, edgecolor="black", linewidth=0.8, zorder=5,
               label="Experiment, 800 °C")
    ax.scatter(exact["xFe"], exact["exp_O2_capacity_1100_umol_g"], marker="o", s=64,
               facecolor=color_1100, edgecolor="black", linewidth=0.8, zorder=5,
               label="Experiment, 1100 °C")

    # Annotate variants under experimental positions.
    for _, row in exact.iterrows():
        ax.annotate(row["variant"], xy=(row["xFe"], 102), xytext=(0, 0),
                    textcoords="offset points", ha="center", va="bottom", fontsize=8.2)

    ax.set_xlabel(r"Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel(r"O$_2$ capacity ($\mu$mol O$_2$ g$^{-1}$)")
    ax.set_xlim(0.095, 0.455)
    ax.set_ylim(95, 320)
    ax.set_xticks([0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45])
    ax.grid(True, alpha=0.25, linewidth=0.6)
    ax.set_title(r"O$_2$ exchange capacity")

    # Two-column legend for readability.
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, frameon=True, fontsize=8.3)

    fig.tight_layout()
    fig.savefig(args.out_pdf, bbox_inches="tight")
    fig.savefig(args.out_png, dpi=300, bbox_inches="tight")
    plt.close(fig)

  
    print(f"Saved: {args.out_pdf}")
    print(f"Saved: {args.out_png}")


if __name__ == "__main__":
    main()
