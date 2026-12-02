# PCO hydrogen transient models

Download the `experimental/sfr/kinetic_modeling/` data directory from
the [S4E PCO data mirror](https://s4e.ai/publications/2026-pco-phase-allocation-tcws/data/).
Keep its `inputs/` and `outputs/` folders together. The scripts use
Python 3, NumPy, SciPy, and Matplotlib.

```sh
python fit_kinetics.py --data-dir /path/to/kinetic_modeling --output-dir /path/to/new_fits
python check_endpoint_sensitivity.py --data-dir /path/to/kinetic_modeling --output-dir /path/to/new_fits
```

The first command fits the six outlet traces and writes new tables and
a transient plot. The second checks the sensitivity in Table S8C and
uses the published fit table to report the differences in Table S9.
The archived Fig. S16 PDF (`fig_s16.pdf`) is in the S4E `outputs/` folder.
