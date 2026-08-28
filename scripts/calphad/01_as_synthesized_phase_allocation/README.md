# 1. As-synthesized phase allocation

This module establishes the rocksalt/spinel phase allocation used as the initial state for subsequent oxygen-capacity and water-splitting calculations.

## Method

Air-equilibrium temperature scans were calculated for the Fe-lean, baseline, and Fe-rich compositions. A reference temperature was selected by minimizing the root-mean-square error between calculated and XRD/Rietveld spinel mass fractions across the three compositions. The scan covers 500-1300 degrees C in 10 degrees C increments. A separate Fe-composition sweep evaluates `x_Fe = 0.10-0.50` at the calibrated reference condition.

The manuscript comparison gives calculated spinel fractions of 21.2, 43.6, and 64.1 wt% for Fe-lean, baseline, and Fe-rich PCO, respectively, compared with Rietveld values of 25.8, 45.9, and 59.0 wt% (RMSE 4.2 wt%).

## Files

- `project/TaskA_asfabricated_TCOX13_freezein.tcu` : Thermo-Calc project.
- `raw_data/TaskA_*_Tscan_air_TOX13.xls` : composition-specific air temperature scans.
- `raw_data/TaskA_FeSweep_Tfreeze880_air_TOX13.xls` : Fe-composition sweep at the selected reference condition.
- `scripts/process_taskA_figure6a_data.py` : converts Thermo-Calc exports into figure-ready tables.
- `scripts/plot_taskA_figure6a.py` : plots the phase-allocation comparison.
- `figure_data/` : XRD points, interpolated values, processed rows, and the Figure 6a workbook.

## Reproduction

Run the processing script from this module after confirming its input paths, then run the plotting script on the generated CSV files. Thermo-Calc is only required to regenerate the `.xls` exports; downstream processing uses the archived exports.
