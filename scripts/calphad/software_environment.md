# Software Environment

Thermodynamic calculations were performed in Thermo-Calc 2024b with the
licensed TCOX13 Metal Oxide Solutions database. Thermo-Calc project files and
raw table exports are included for provenance, but Thermo-Calc and TCOX13 are
not redistributed here.

Python post-processing was run with Python 3. The public scripts use these
packages where needed:

- `numpy`
- `pandas`
- `matplotlib`

Some workbook-preparation scripts also call `artifact_tool`, which was
available in the original processing environment. Processed CSV and workbook
outputs are included so readers can inspect the numerical results without
recreating that local environment.
