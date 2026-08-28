#!/usr/bin/env python3

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Dict, List

import matplotlib.pyplot as plt


def read_csv_float(path: str | Path) -> List[Dict[str, float]]:
    rows: List[Dict[str, float]] = []
    with Path(path).open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append({k: float(v) for k, v in row.items() if k != "variant"})
    return rows


def read_xrd_csv(path: str | Path) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    with Path(path).open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(
                {
                    "variant": row["variant"],
                    "xFe": float(row["xFe"]),
                    "XRD_HALITE_wt_percent": float(row["XRD_HALITE_wt_percent"]),
                    "XRD_SPINEL_wt_percent": float(row["XRD_SPINEL_wt_percent"]),
                }
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Create Figure 6a for Task A.")
    parser.add_argument("--plot-data", default="TaskA_Figure6a_plot_data.csv")
    parser.add_argument("--xrd-data", default="TaskA_Figure6a_XRD_points.csv")
    parser.add_argument("--out-pdf", default="Figure6a_CALPHAD_Tfreeze880.pdf")
    parser.add_argument("--out-png", default="Figure6a_CALPHAD_Tfreeze880.png")
    args = parser.parse_args()

    plot_rows = read_csv_float(args.plot_data)
    xrd_rows = read_xrd_csv(args.xrd_data)
    plot_rows = sorted(plot_rows, key=lambda r: r["xFe"])

    x = [r["xFe"] for r in plot_rows]
    halite = [r["HALITE_wt_percent"] for r in plot_rows]
    spinel = [r["SPINEL_wt_percent"] for r in plot_rows]
    ratio = [r["HALITE_SPINEL_weight_ratio"] for r in plot_rows]

    x_xrd = [float(r["xFe"]) for r in xrd_rows]
    xrd_halite = [float(r["XRD_HALITE_wt_percent"]) for r in xrd_rows]
    xrd_spinel = [float(r["XRD_SPINEL_wt_percent"]) for r in xrd_rows]

    fig, ax = plt.subplots(figsize=(7.2, 4.8))

    line_halite, = ax.plot(x, halite, linewidth=2.2, label="HALITE / rocksalt, calc.")
    line_spinel, = ax.plot(x, spinel, linewidth=2.2, label="SPINEL, calc.")

    ax.scatter(
        x_xrd,
        xrd_halite,
        marker="o",
        s=54,
        facecolors="none",
        edgecolors=line_halite.get_color(),
        linewidths=1.6,
        label="rocksalt, XRD",
        zorder=5,
    )
    ax.scatter(
        x_xrd,
        xrd_spinel,
        marker="s",
        s=54,
        facecolors="none",
        edgecolors=line_spinel.get_color(),
        linewidths=1.6,
        label="spinel, XRD",
        zorder=5,
    )

    ax.set_xlabel("Nominal Fe cation fraction, $x_{Fe}$")
    ax.set_ylabel("Solid-normalized phase fraction (wt%)")
    ax.set_xlim(0.09, 0.51)
    ax.set_ylim(0, 100)
    ax.grid(True, linestyle="--", linewidth=0.6, alpha=0.55)

    ax2 = ax.twinx()
    line_ratio, = ax2.plot(x, ratio, linestyle="--", linewidth=2.0, label="rocksalt/spinel ratio, calc.")
    ax2.set_ylabel("HALITE/SPINEL weight ratio")
    ax2.set_ylim(0, max(ratio) * 1.10)

    # Combine legends from both axes.
    handles1, labels1 = ax.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(handles1 + handles2, labels1 + labels2, loc="center left", bbox_to_anchor=(1.16, 0.50), frameon=False)


    fig.tight_layout()
    fig.savefig(args.out_pdf, bbox_inches="tight")
    fig.savefig(args.out_png, dpi=600, bbox_inches="tight")
    print(f"Saved {args.out_pdf}")
    print(f"Saved {args.out_png}")


if __name__ == "__main__":
    main()
