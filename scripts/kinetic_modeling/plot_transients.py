from argparse import ArgumentParser
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MultipleLocator


def read_series(path, columns):
    grouped = defaultdict(lambda: defaultdict(list))
    with path.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            series = grouped[row["condition"]]
            for key in columns:
                series[key].append(float(row[key]))
    return grouped


def plot_transients(directory):
    rates = read_series(directory / "outlet_rates.csv", ("bin_mid_s", "measured_rate_umol_g_s", "SD_rate_umol_g_s"))
    totals = read_series(directory / "cumulative_yields.csv", ("edge_s", "measured_capacity_pct", "SD_capacity_pct"))
    figure = plt.figure(figsize=(10.6, 7.45))
    figure.suptitle("Hydrogen evolution during steam oxidation", y=0.988, fontsize=15)
    grid = figure.add_gridspec(2, 3, left=0.097, right=0.985, top=0.865, bottom=0.085, hspace=0.40, wspace=0.22)
    compositions = ("Fe-lean", "Baseline", "Fe-rich")
    for i, temperature in enumerate((800, 1100)):
        for j, composition in enumerate(compositions):
            name = f"{composition.replace('-', '_')}_{temperature}C"
            subgrid = grid[i, j].subgridspec(2, 1, hspace=0.16)
            upper = figure.add_subplot(subgrid[0])
            lower = figure.add_subplot(subgrid[1], sharex=upper)
            data = totals[name]
            upper.plot(np.array(data["edge_s"]) / 60, data["measured_capacity_pct"], color="black", linewidth=1.3, label="Measured outlet")
            upper.plot(np.array(data["edge_s"]) / 60, data["SD_capacity_pct"], color="#b64327", linestyle="--", linewidth=1.55, label="Coupled model (SD)")
            data = rates[name]
            lower.plot(np.array(data["bin_mid_s"]) / 60, data["measured_rate_umol_g_s"], color="black", linewidth=1.05)
            lower.plot(np.array(data["bin_mid_s"]) / 60, data["SD_rate_umol_g_s"], color="#b64327", linestyle="--", linewidth=1.45)
            upper.set_title(f"{composition}, {temperature} °C", loc="left", fontsize=11, pad=6)
            upper.set_ylim((-0.5, 20.5) if i == 0 else (-5.0, 25.0))
            lower.set_ylim((-0.052, 0.153) if i == 0 else (-0.205, 0.225))
            upper.yaxis.set_major_locator(MultipleLocator(5))
            lower.yaxis.set_major_locator(MultipleLocator(0.05 if i == 0 else 0.1))
            upper.tick_params(labelbottom=False)
            lower.xaxis.set_major_locator(MultipleLocator(10))
            lower.set_xlabel("Time after valve switch (min)", fontsize=9)
            if j == 0:
                upper.set_ylabel(r"Cumulative H$_2$" + "\n" + r"(% of $Y_\infty$)", fontsize=9)
                lower.set_ylabel(r"H$_2$ rate" + "\n" + r"($\mu$mol g$^{-1}$ s$^{-1}$)", fontsize=9)
            for axis in (upper, lower):
                axis.set_xlim(0, 60)
                axis.set_axisbelow(True)
                axis.grid(axis="y", color="#dadada", linewidth=0.6)
                axis.tick_params(labelsize=8, length=3)
                axis.spines[["top", "right"]].set_visible(False)
    handles, labels = figure.axes[0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="upper center", ncol=2, frameon=False, fontsize=10, bbox_to_anchor=(0.50, 0.952))
    figure.savefig(directory / "hydrogen_evolution_transients.png", dpi=320, facecolor="white")
    plt.close(figure)


if __name__ == "__main__":
    parser = ArgumentParser(description="Plot PCO transients from saved fits.")
    parser.add_argument("--output-dir", required=True, type=Path)
    plot_transients(parser.parse_args().output_dir)
