"""Reproduce the reported reference-temperature sensitivity from archived scans."""

from argparse import ArgumentParser
import csv
from math import sqrt
from pathlib import Path


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def state(row):
    value = {k: float(v) for k, v in row.items()
             if k not in {"composition", "reference_temperature_c"}}
    rock = value["halite_amount_mol"] * (1 - value["halite_o_fraction"])
    spinel = value["spinel_amount_mol"] * (1 - value["spinel_o_fraction"])
    mass = value["halite_mass_g"] + value["spinel_mass_g"]
    z_fe = value["spinel_fe_fraction"] / (1 - value["spinel_o_fraction"])
    return rock, spinel, mass, z_fe


def calculate(data):
    task_a = data / "calphad/01_as_synthesized_phase_allocation/figure_data"
    task_c = data / "calphad/03_oxygen_capacity/figure_data"
    scan = {(r["composition"], int(r["reference_temperature_c"])): r
            for r in read(task_a / "reference_temperature_scan_points.csv")}
    xrd = {r["variant"]: r for r in read(task_a / "taska_figure_6a_xrd_points.csv")}
    original = {(float(r["xFe"]), int(r["T_C"])): r
                for r in read(task_c / "taskc_capacity_contributions_with_path_components.csv")}
    def rms(t):
        residuals = []
        for sample, r in xrd.items():
            row = scan[sample,t]
            fraction = 100 * float(row["spinel_mass_g"]) / state(row)[2]
            residuals.append(fraction - float(r["XRD_SPINEL_wt_percent"]))
        return sqrt(sum(x*x for x in residuals)/len(residuals))
    print(f"Minimum XRD residual in the 850–910 °C scan: {min(range(850, 911, 10), key=rms)} °C")
    results = []
    for sample,r in xrd.items():
        fe = float(r["xFe"])
        rock0, spinel0, mass0, _ = state(scan[sample,880])
        for t in (850,880,910):
            rock, spinel, mass, z_fe = state(scan[sample,t])
            capacities = []
            for oxidation in (800,1100):
                row = original[fe,oxidation]
                # Keep both packet exchanges per cation at the 880 °C
                # reference values while changing packet amounts and mass.
                c = (rock/rock0 * float(row["HALITE_contribution_final"]) +
                     spinel/spinel0 * float(row["SPINEL_contribution_final"]))
                capacities.append(mass0/mass*c)
            results.append(dict(
                composition=sample, reference_temperature_c=t,
                spinel_associated_cation_fraction=spinel/(rock+spinel),
                local_spinel_fe_fraction=z_fe, o2_capacity_at_800c_umol_g=capacities[0],
                o2_capacity_at_1100c_umol_g=capacities[1],
            ))
    return results


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = calculate(args.data_dir)
    with args.output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
