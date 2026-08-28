#!/usr/bin/env python3
"""Plot the interpolated Fe-rich Figure 6b panel from rectangular T-log10(pO2) data."""

from pathlib import Path
import math
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

plot_data = Path("taskb1_fe_rich_Figure6b_interpolated_long_v2.csv")
overlay_data = Path("taskb1_fe_rich_Figure6b_overlay_points_v2.csv")
out_pdf = Path("Figure6b_Ferich_interpolated_panel_v2.pdf")
out_png = Path("Figure6b_Ferich_interpolated_panel_v2.png")

def main():
    df = pd.read_csv(plot_data)
    overlay = pd.read_csv(overlay_data)

    T = np.sort(df["temperature_C"].unique())
    P = np.sort(df["log10_pO2_bar"].unique())
    Z = (df.pivot(index="log10_pO2_bar", columns="temperature_C", values="w_SPINEL_solid_pct")
           .sort_index(axis=0)
           .sort_index(axis=1)
           .to_numpy())

    fig, ax = plt.subplots(figsize=(7.4, 5.8))
    cf = ax.contourf(T, P, Z, levels=np.linspace(0, 100, 21))
    cs = ax.contour(T, P, Z, levels=[20, 40, 50, 60, 80])
    ax.clabel(cs, fmt="%d", fontsize=8)

    red = overlay[overlay["group"] == "Reduction"]
    ox = overlay[overlay["group"] == "O2_capacity"]
    ax.scatter(red["temperature_C"], red["log10_pO2_bar"], marker="*", s=120, zorder=5)
    ax.scatter(ox["temperature_C"], ox["log10_pO2_bar"], marker="o", s=45, zorder=5)

    ax.annotate("Reduction", xy=(1300, -6.0), xytext=(1220, -5.5),
                arrowprops=dict(arrowstyle="->", lw=0.8), fontsize=8)
    ax.annotate("O$_2$ oxidation", xy=(950, math.log10(2e-4)), xytext=(980, -3.2),
                arrowprops=dict(arrowstyle="->", lw=0.8), fontsize=8)

    cbar = fig.colorbar(cf, ax=ax)
    cbar.set_label(r"SPINEL in solids, $w_{\mathrm{SPINEL}}^{(\mathrm{solid})}$ (wt%)")

    ax.set_xlabel("Temperature (°C)")
    ax.set_ylabel(r"$\log_{10}(p_{\mathrm{O_2}}/\mathrm{bar})$")
    ax.set_xlim(T.min(), T.max())
    ax.set_ylim(P.min(), P.max())
    ax.set_title("Figure 6b Fe-rich panel")

    fig.tight_layout()
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=300)




if __name__ == "__main__":
    main()
