# 2026 PCO Phase Allocation TCWS

This repository provides processing scripts and documentation for the
manuscript:
**"Iron-Driven Phase Allocation Amplifies Hydrogen Production in
Poly-Cation Oxides"**.

The repository keeps analysis code separate from large experimental files
and CALPHAD export files. Bulk data are distributed through the S4E web
mirror and through the journal submission archive.

- **Input data:** XRD/Rietveld records, SEM/EDS images, transmission and
  scanning-transmission electron microscopy records, auxiliary TGA data,
  Sandia stagnation-flow reactor data, and CALPHAD inputs and exports.
- **Analysis scripts:** CALPHAD post-processing and plotting scripts, plus
  SEM/EDS color-map utilities.
- **Output:** Figure-ready processed data and rendered calculation figures
  are included in the external data mirror.

## Repository Structure

- `scripts/calphad/`: CALPHAD processing, plotting, and reference-temperature sensitivity scripts.
- `scripts/sem_eds_color_maps/`: SEM/EDS color-map utilities.
- `scripts/kinetic_modeling/`: water-splitting transient and endpoint analysis.
- `scripts/reactor_analysis/`: paired gas integrations and uncertainty propagation.
- `scripts/xrd/replacement_baseline/`: replacement-batch diffraction comparison.
- `DATA/`: local upload staging tree, ignored by Git.
- `JOURNAL_UPLOAD/`: local journal archive, ignored by Git.
- `DATA_LINKS.md`: S4E data mirror map.
- `UPLOAD_INSTRUCTIONS.md`: suggested rsync commands.
- `REVIEW_LICENSE.md`: review-period reuse statement.

## Bulk Data

The intended public data mirror is:

```text
https://s4e.ai/publications/2026-pco-phase-allocation-tcws/data/
```

The local `DATA/` directory mirrors that URL structure. It is excluded from
Git so that large microscopy files, instrument exports, and compressed
archives do not enter the public code history.
The mirror is organized as a browsable file tree. Compressed archives are kept
only for provenance and journal-upload convenience.

## Software Notes

The CALPHAD calculations were performed with Thermo-Calc 2024b and the
TCOX13 Metal Oxide Solutions database. Thermo-Calc and TCOX13 are licensed
resources and are not redistributed. The data mirror contains Thermo-Calc
project files and exported tables for reproducibility.

## Review Status

This repository is prepared for manuscript review. Please see
`REVIEW_LICENSE.md` for the review-period reuse statement.

See the [figure and table data guide](FIGURE_TABLE_DATA.md) for the data and scripts supporting the revised results.
