# CALPHAD calculations

This directory contains the thermodynamic calculations used to connect Fe stoichiometry, phase allocation, oxygen exchange, and hydrogen production in Fe–Mg–Co–Ni poly-cation oxides.

Calculations were performed in Thermo-Calc 2024b using the TCOX13 Metal Oxide Solutions database. Unless stated otherwise, the model retains `HALITE`, `SPINEL`, and `GAS`. The total metal-cation amount is one mole, with Fe fraction `x_Fe` and Mg, Co, and Ni each equal to `(1 - x_Fe)/3`.

## Analysis sequence

1. [`1_As-synthesized_phase_allocation/`](1_As-synthesized_phase_allocation/) calibrates the reference phase allocation against XRD/Rietveld phase fractions.
2. [`2_Temperature-oxygen-potential_phase_evolution/`](2_Temperature-oxygen-potential_phase_evolution/) maps phase evolution versus temperature and oxygen partial pressure.
3. [`3_Oxygen_capacity/`](3_Oxygen_capacity/) evaluates oxygen capacity with phase-associated cation packets and local-equilibrium constraints.
4. [`4_Hydrogen_production/`](4_Hydrogen_production/) separates reduction inventory, steam-equilibrium recovery, and finite-time hydrogen yield.
5. [`5_Phase_sensitivity_of_hydrogen_yield/`](5_Phase_sensitivity_of_hydrogen_yield/) tests whether a broader candidate-phase set changes the hydrogen-yield conclusions.
6. [`6_Oxygen_capacity_global_equilibrium/`](6_Oxygen_capacity_global_equilibrium/) provides an unrestricted global-equilibrium comparison.
7. [`Figures/`](Figures/) collects rendered calculation figures; numerical source data remain in each module's `figure_data/` directory.

## Common thermodynamic conditions

| State | Temperature | Total pressure | Gas constraint |
|---|---:|---:|---|
| Air reference | variable | 1 bar | `pO2 = 0.21 bar` |
| Oxygen-capacity path | 800–1300 °C | 0.1 bar | `pO2 = 2e-4 bar` |
| Thermal reduction for H2 analysis | 1300 °C | 0.1 bar | `pO2 = 1e-6 bar` |
| Steam oxidation | 800 or 1100 °C | 0.1 bar | 40 mol% H2O in the gas reservoir |


## Directory convention

- `project/` — Thermo-Calc project files (`.tcu`).
- `raw_data/` — direct Thermo-Calc exports and intermediate calculation tables.
- `scripts/` — processing and plotting code.
- `figure_data/` — processed numerical values used for the manuscript figures.
- `environment/` — software and Python dependency notes, when retained for the module.

The `.tcu` files require a licensed Thermo-Calc/TCOX13 installation. The exported tables and Python scripts allow inspection and reproduction of the downstream data processing without rerunning Thermo-Calc.
