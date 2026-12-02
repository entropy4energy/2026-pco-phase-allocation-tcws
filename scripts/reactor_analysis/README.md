# Reactor integrations and uncertainty propagation

Use the `DATA/` tree from the complete revised archive on the
[S4E data mirror](https://s4e.ai/publications/2026-pco-phase-allocation-tcws/data/).
The scripts require Python 3.10 or later and NumPy 2.0 or later. Supply
the same data root to each command and write the results to a separate
directory.

```sh
python paired_gas_balance.py --data-dir /path/to/DATA --output-dir /path/to/results
python background_1100c.py --data-dir /path/to/DATA --output-dir /path/to/results
python direct_and_propagated.py --data-dir /path/to/DATA --output-dir /path/to/results
```

The gas-balance script starts with the calibrated reactor records in
`experimental/sfr/raw_json/`. It evaluates hot and cool oxygen baselines
on the same trace and propagates baseline, timing, and calibration
uncertainties. The background script uses the archived gross and net
hydrogen features, the original valve markers, and the fit volumes in
`experimental/sfr/water_splitting_revision/analysis_inputs/`.
The fit volumes are indexed by the verified specimen assignments.

The direct-cycle script integrates the reduction and uptake features,
varies their integration windows and baselines, and propagates those
uncertainties through fixed CALPHAD reconstruction inputs. It uses the
existing figure-data exports under `calphad/03_oxygen_capacity/` and
`calphad/04_hydrogen_production/`. Published propagation outputs are in
`calphad/04_hydrogen_production/figure_data/uncertainty_propagation/`.
The experimental integrations and correction estimates are in the SFR
branch. The scripts operate on archived measurements and computed
tables. Thermo-Calc is needed only to regenerate the original
thermodynamic exports.
