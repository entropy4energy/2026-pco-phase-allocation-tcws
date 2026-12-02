# Replacement baseline diffraction comparison

Use the `experimental/xrd/` directory from the
[S4E data mirror](https://s4e.ai/publications/2026-pco-phase-allocation-tcws/data/).
It includes the original pattern, the archived refinement model and
export, and the replacement-batch measurements.

Run with Python 3, NumPy, and Matplotlib.

```sh
python compare_baseline.py --data-dir /path/to/xrd --output-dir /path/to/fit_outputs
```

The command writes the model-sensitivity tables and diffraction plot
supporting Table S16 and Fig. S21. Add `--check-inputs` to check the
patterns and archived model without running the fits.
