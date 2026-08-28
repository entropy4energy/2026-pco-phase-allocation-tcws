# 5. Phase sensitivity of hydrogen yield

This module audits whether the hydrogen-yield conclusions depend on restricting the CALPHAD model to `HALITE`, `SPINEL`, and `GAS`.

## Method

The reduction, deeper-reduction, and steam-equilibrium calculations are repeated with the broader candidate phase set `CORUNDUM`, `ALPHA_SPINEL`, `IONIC_LIQ`, `FCC_A1`, `BCC_A2`, and `HCP_A3` restored in addition to the main phases. Calculations cover the same 13-composition grid and steam temperatures (800 and 1100 degrees C) used in the hydrogen-production analysis.

No restored phase acquires a positive equilibrium amount under the audited conditions. The resulting differences are negligible: maximum deviations are approximately `2.07e-10 micromol/g` for reduction inventory, `7.94e-4 micromol/g` for equilibrium H2, and `6.29e-5 micromol/g` for reconstructed 60-minute H2 yield.

## Files

- `project/D1_13x_SENS_RED_ALL_*` : broader-phase reduction calculations.
- `project/d2_13x_sens_red_s_deep.tcu` : deeper-reduction sensitivity calculation.
- `project/D4_13x_SENS_WS800_ALL_*` and `D4_13x_SENS_WS1100_ALL_*` : steam calculations.
- `raw_data/01_broad_phase_local_equilibrium/` : local-equilibrium sensitivity exports.
- `raw_data/02_broad_phase_deeper_reduction/` : deeper-reduction exports.
- `raw_data/03_broad_phase_steam/steam_800/` and `steam_1100/` : steam sensitivity exports.
- `scripts/postprocess_taskd_broader_phase_sensitivity.py` : compares the broad- and restricted-phase results.
- `figure_data/taskd_broader_phase_sensitivity_postprocessing.xlsx` : compiled audit results.

This directory is a robustness check; the primary hydrogen-production workflow remains in `../04_hydrogen_production/`.
