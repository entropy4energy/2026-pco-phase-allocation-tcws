# 3. Oxygen capacity

This module calculates oxygen capacity while retaining phase-associated cation inventories established by the as-synthesized phase allocation.

## Method

Thirteen compositions (`x_Fe = 0.100, 0.125, ..., 0.400`) are represented as fixed cation packets. Each packet is reduced at 1300 degrees C and oxidized at 800 or 1100 degrees C under `pO2 = 2e-4 bar` and total pressure 0.1 bar. The local-equilibrium endpoint preserves packet identities. A deeper-reduction endpoint allows the spinel-associated inventory to transform to rocksalt-like `HALITE + GAS` during reduction. Experimental capacities define the fitted mixing fraction between these endpoints.

## Files

- `project/C0_GasCheck/` : gas-condition validation projects.
- `project/C1_FreezePackets/` : phase-associated packet construction.
- `project/C3_LocalEquilibrium/` : local-equilibrium capacity calculations.
- `raw_data/C0_GasCheck/` through `raw_data/C5_DeeperReduction/` : calculation exports and endpoint data.
- `scripts/prepare_taskC_insight_data.py` : assembles model, packet, experimental, and fitted tables.
- `scripts/plot_taskC_insights.py` : generates oxygen-capacity diagnostic figures.
- `figure_data/` : numerical capacity summaries, packet contributions, intrinsic oxygen swings, experimental points, lambda anchors/fits, and the Figure 6c workbook.

## Interpretation

This is the manuscript's phase-associated local-equilibrium model. The unrestricted global-equilibrium diagnostic is provided separately in `../06_oxygen_capacity_global_equilibrium/`.
