# CALPHAD calculations

This directory contains the thermodynamic calculations used to connect Fe stoichiometry, phase allocation, oxygen exchange, and hydrogen production in Fe-Mg-Co-Ni poly-cation oxides.

Calculations were performed in Thermo-Calc 2024b using the TCOX13 Metal Oxide Solutions database. Unless stated otherwise, the model retains `HALITE`, `SPINEL`, and `GAS`. The total metal-cation amount is one mole, with Fe fraction `x_Fe` and Mg, Co, and Ni each equal to `(1-x_Fe)/3`.

## Analysis sequence

1. [`01_as_synthesized_phase_allocation/`](01_as_synthesized_phase_allocation/) calibrates the reference phase allocation against XRD/Rietveld phase fractions.
2. [`02_temperature_oxygen_potential_phase_evolution/`](02_temperature_oxygen_potential_phase_evolution/) maps phase evolution versus temperature and oxygen partial pressure.
3. [`03_oxygen_capacity/`](03_oxygen_capacity/) evaluates oxygen capacity with phase-associated cation packets and local-equilibrium constraints.
4. [`04_hydrogen_production/`](04_hydrogen_production/) separates reduction inventory, steam-equilibrium recovery, and finite-time hydrogen yield.
5. [`05_phase_sensitivity_hydrogen_yield/`](05_phase_sensitivity_hydrogen_yield/) tests whether a broader candidate-phase set changes the hydrogen-yield conclusions.
6. [`06_oxygen_capacity_global_equilibrium/`](06_oxygen_capacity_global_equilibrium/) provides an unrestricted global-equilibrium comparison.
7. [`figures/`](figures/) collects rendered calculation figures; numerical source data remain in each module's `figure_data/` directory.

## Common thermodynamic conditions

| State | Temperature | Total pressure | Gas constraint |
|---|---:|---:|---|
| Air reference | variable | 1 bar | `pO2 = 0.21 bar` |
| Oxygen-capacity path | 800-1300 degrees C | 0.1 bar | `pO2 = 2e-4 bar` |
| Thermal reduction for H2 analysis | 1300 degrees C | 0.1 bar | `pO2 = 1e-6 bar` |
| Steam oxidation | 800 or 1100 degrees C | 0.1 bar | 40 mol% H2O in the gas reservoir |


## Directory convention

- `project/` : Thermo-Calc project files (`.tcu`).
- `raw_data/` : direct Thermo-Calc exports and intermediate calculation tables.
- `scripts/` : processing and plotting code.
- `figure_data/` : processed numerical values used for the manuscript figures.

Module directories use lowercase snake case for navigation.
Raw export folders and files in the public data mirror use normalized names.
The mirror includes `filename_map.tsv` to connect those names to the original
Thermo-Calc export names.

The `.tcu` files require a licensed Thermo-Calc/TCOX13 installation. The exported tables and Python scripts allow inspection and reproduction of the downstream data processing without rerunning Thermo-Calc.
See [`software_environment.md`](software_environment.md) for software and
package requirements.
