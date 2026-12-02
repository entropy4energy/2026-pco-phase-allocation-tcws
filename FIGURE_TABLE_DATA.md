# Data and code for the revised manuscript

Paths in the data column are relative to the
[S4E data mirror](https://s4e.ai/publications/2026-pco-phase-allocation-tcws/data/).
The [data links](DATA_LINKS.md) identify the original submission archive
and the complete revised manuscript dataset.

| Manuscript or SI item | Data and numerical outputs on S4E | Calculation or source |
| --- | --- | --- |
| Table I, Figs. S8–S9 | `experimental/tem_stem/phase_identification/` contains numerical phase compositions and the two processed phase-identification panels. | STEM-EDS compositions are the values reported in Table I. The PDFs preserve the images, elemental maps and diffraction panels. |
| Tables S5–S6 | `experimental/sem_eds/2025_04_15_baseline_spot_analysis/`, including spot reports and `processed/pco_baseline_spots_avg.xlsx`. | Twelve spot reports and their elemental statistics. |
| Table S7 | `calphad/03_oxygen_capacity/figure_data/reference_temperature_sensitivity.csv` | [Reference-temperature replay](scripts/calphad/reference_temperature_sensitivity/README.md) uses the archived temperature-scan points and fixed 880 °C packet exchanges. |
| Figs. S14–S15 | `calphad/04_hydrogen_production/figure_data/taskd_packet_phase_contributions.csv` and `taskd_phase_resolved_source_allocation_13x_final_model.xlsx` | [CALPHAD hydrogen-production workflow](scripts/calphad/04_hydrogen_production/README.md). |
| Fig. 5, Table II | `experimental/sfr/raw_json/`, `experimental/sfr/water_splitting_revision/gas_balance.csv`, `figure_5_points.csv`, and the direct-capacity and correction files listed below | [Reactor analysis](scripts/reactor_analysis/README.md). The hydrogen performance points use the original saved features. The gas-balance panel uses the matched run integrals. |
| Table S4, panels A–B | `calphad/05_phase_sensitivity_hydrogen_yield/figure_data/taskd_broader_phase_sensitivity_postprocessing.xlsx`, Task C packet contributions, and the kinetic conditions and packet states | The broader-phase workbook gives panel A. Panel B uses the instrumental uncertainty and fixed packet model at the experimental compositions. |
| Table S4, panel C | `calphad/04_hydrogen_production/figure_data/uncertainty_propagation/direct_and_propagated.csv` and `composition_contrasts.csv` | [Direct capacity and propagation](scripts/reactor_analysis/direct_and_propagated.py). Inputs are the original CALPHAD figure-data exports, kinetic conditions and packet states, direct-cycle selections, and hydrogen uncertainty inputs. |
| Table S8, panel C | `experimental/sfr/kinetic_modeling/outputs/endpoint_steam_sensitivity.csv` and kinetic input tables | [Endpoint sensitivity](scripts/kinetic_modeling/check_endpoint_sensitivity.py). |
| Fig. S16, Tables S9–S10 | `experimental/sfr/kinetic_modeling/` contains all six input traces, conditions, fit parameters, outlet rates, cumulative yields, and `outputs/fig_s16.pdf` | [Kinetic scripts](scripts/kinetic_modeling/README.md). The included PDF is the published figure. |
| Table S11 | `experimental/sfr/raw_json/` and the H₂ and 1100 °C O₂ yield-uncertainty CSVs in `experimental/sfr/water_splitting_revision/analysis_inputs/` | Saved hydrogen feature integrals and tabulated measurement uncertainty components used by the propagation script. |
| Fig. S17, Table S12 | `experimental/sfr/raw_json/`, `experimental/sfr/water_splitting_revision/gas_balance.csv` and `figure_s17/` | [Paired gas balance](scripts/reactor_analysis/paired_gas_balance.py) calculates the hot and cool integrals and uncertainty contributions. |
| Table S13 | `experimental/sfr/raw_json/` and `experimental/sfr/water_splitting_revision/direct_feature_comparison.csv` | [Direct capacity and propagation](scripts/reactor_analysis/direct_and_propagated.py) reads the stored features and independently integrates the time-window selections. |
| Fig. S18, Table S14 | `experimental/sfr/water_splitting_revision/`, including `uncorrected_1100c/`, `analysis_inputs/background_fit_volumes.csv`, `verify_1100c_background.csv`, `joint_1100c_h2.csv`, and `figure_s18/` | [Background correction](scripts/reactor_analysis/background_1100c.py) verifies the correction against the original gross and net SFR traces. The archived fit volumes are inputs. |
| Fig. S19 | `experimental/sfr/replacement_baseline_800c/` contains the source workbook, two trace CSVs, and plot exports | The workbook's TCWS sheet contains the measured data. H₂ and O₂ retain separate time axes. |
| Fig. S20, Table S15 | `experimental/sem_eds/fe_map_threshold_sensitivity/` contains the published overlays, threshold results and initial binary masks | The threshold table gives the pore-excluded fractions. The initial masks use the full field. |
| Fig. S21, Table S16 | `experimental/xrd/` contains the original pattern, model and refinement export. `replacement_baseline/` contains the second pattern, comparison and fit tables. | [Diffraction comparison](scripts/xrd/replacement_baseline/README.md). |
