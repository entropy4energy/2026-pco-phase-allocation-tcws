# 6. Oxygen capacity under global equilibrium

This module provides an unrestricted global-equilibrium oxygen-capacity calculation for comparison with the phase-associated local-equilibrium model in `../03_oxygen_capacity/`.

## Method

The Fe-composition sweep is equilibrated directly at the reduction state (1300 degrees C) and at oxidation states of 800 and 1100 degrees C under `pO2 = 2e-4 bar` and total pressure 0.1 bar. Unlike the packet model, cations may repartition freely between phases at every state.

For Fe-lean, baseline, and Fe-rich PCO, the calculated global-equilibrium capacities are 229.4, 243.7, and 242.9 micromol O2/g at 800 degrees C and 181.0, 188.0, and 181.1 micromol O2/g at 1100 degrees C. The composition trend differs from experiment, motivating the phase-associated cation-inventory treatment used in the main model.

## Files

- `project/taskc_o2capacity_fesweep_tcox13.tcu` : Thermo-Calc composition-sweep project.
- `raw_data/TaskC_RED_1300_*`, `TaskC_OX_800_*`, and `TaskC_OX_1100_*` : sweep exports.
- `raw_data/TaskC_SE_*` : exact Fe-lean, baseline, and Fe-rich state evaluations.
- `scripts/process_taskC_figure6c_data.py` : processes direct states and capacity curves.
- `scripts/plot_taskC_figure6c.py` : plots the global-equilibrium comparison.
- `figure_data/` : exact state points, processed state tables, smooth curves, and long-format plotting data.

## Software

Thermodynamic calculations require Thermo-Calc 2024b with TCOX13. Python post-processing uses `numpy`, `pandas`, and `matplotlib`.
