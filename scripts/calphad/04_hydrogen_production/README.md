# 4. Hydrogen production

This module connects reduction-created oxygen inventory to equilibrium steam recovery and the finite-time hydrogen yield measured after 60 minutes.

## Method

Phase-associated endpoints are recalculated for thermal reduction at 1300 degrees C, `pO2 = 1e-6 bar`, and total pressure 0.1 bar. Steam oxidation is evaluated at 800 and 1100 degrees C with a 40 mol% H2O gas reservoir. The analysis distinguishes three stages: reduction-created inventory, steam-equilibrium recoverable capacity, and finite-time yield. A fitted utilization factor describes the final kinetic limitation. Hydrogen-product-pressure scans test the sensitivity of the equilibrium recovery step.

## Files

- `project/D1_*` and `project/D2_*` : reduction endpoint projects for the 13-composition sweep.
- `project/TaskD_D4_Steam_*` : steam-equilibrium projects at 800 and 1100 degrees C.
- `raw_data/1_13x_HALITE_Reduced_Endmembers/` and `2_13x_HALITE_Reduced_Endmember/` : reduced-state exports.
- `raw_data/3_STEAM/STEAM_800_pH2scan/` and `STEAM_1100_pH2scan/` : steam/product-H2 sensitivity exports.
- `scripts/process_taskD.py` : primary processing workflow.
- `scripts/prepare_taskD_insight_data.py` : assembles stage, packet, fit, and sensitivity tables.
- `scripts/plot_taskD_H2_equilibrium_maps.py` and `plot_taskD_insights.py` : plotting workflows.
- `figure_data/` : equilibrium maps, experimental points, utilization fits, phase/path contributions, thresholds, and the final model workbook.

## Interpretation

The equilibrium H2 capacity is not the same as the measured 60-minute yield. Use `taskD_stage_funnel.csv` and the associated contribution tables to preserve the distinction between thermodynamic inventory, equilibrium recoverability, and finite-time utilization.
