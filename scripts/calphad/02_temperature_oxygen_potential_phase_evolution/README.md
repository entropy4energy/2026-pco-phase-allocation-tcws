# 2. Temperature-oxygen-potential phase evolution

This module maps the equilibrium rocksalt/spinel phase response of the Fe-lean, baseline, and Fe-rich PCO compositions as functions of temperature and oxygen partial pressure.

## Method

Each composition was calculated independently over 500-1350 degrees C and `pO2 = 1e-10-1e-2 bar` using the `HALITE`, `SPINEL`, and `GAS` phases. Interpolation is used only to generate smooth maps for visualization; oxygen capacities and state-to-state differences in later modules are evaluated from directly calculated states.

## Files

- `project/TaskB1_*_repeated_OneAxis_TOX13.tcu` : composition-specific Thermo-Calc projects.
- `raw_data/taskb1_baseline/`, `taskb1_fe_lean/`, and `taskb1_fe_rich/` : direct calculation exports.
- `scripts/process_taskB1_*_figure6b_interpolated_data_v2.py` : cleans and interpolates exported tables.
- `scripts/plot_taskB1_*_figure6b_interpolated_v2.py` : generates the composition-specific maps.
- `figure_data/` : raw-point, overlay, grouped-curve, interpolated-long, and Origin-compatible tables for Figure 6b.

## Reproduction

For each composition, run the matching processing script on its `raw_data/` subdirectory and then run the matching plotting script. Preserve the direct points when interpreting boundaries; the interpolated tables are presentation products rather than new equilibrium calculations.
