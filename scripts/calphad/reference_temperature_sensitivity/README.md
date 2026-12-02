# Reference-temperature sensitivity

The temperature scan points are a numerical extract of the archived
Task A Thermo-Calc scans. The script uses the XRD spinel fractions
and the phase-associated oxygen-capacity contributions from Task C.
It holds the packet exchanges per cation fixed at the 880 °C reference
and varies the packet amounts and reference mass. Run it with the
published DATA directory to regenerate Table S7.

```sh
python reference_temperature.py --data-dir /path/to/DATA --output table_s7.csv
```
