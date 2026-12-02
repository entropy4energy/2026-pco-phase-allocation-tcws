import csv
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from kinetic_models import fit_model
from plot_transients import plot_transients
from preprocessing import bin_trace


MODELS = ("S", "D", "SD")


def read_rows(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def write_rows(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def packet_balance(conditions, states):
    conditions = {row["condition"]: row for row in conditions}
    balance = []
    for state in states:
        condition = conditions[state["condition"]]
        depth = float(condition["reduction_depth"])
        mass = float(state["m_ref_g"])
        rocksalt = float(state["ncat_rocksalt_mol"]) / mass
        spinel = float(state["ncat_spinel_mol"]) / mass
        local = float(state["spinel_reduced_local_O_per_cation"])
        deep = float(state["spinel_reduced_deep_O_per_cation"])
        uptake_spinel = float(state["spinel_steam_O_per_cation"]) - ((1 - depth) * local + depth * deep)
        uptake_rocksalt = float(state["rocksalt_steam_O_per_cation"]) - float(state["rocksalt_reduced_local_O_per_cation"])
        yield_rocksalt = 1e6 * rocksalt * uptake_rocksalt
        yield_spinel = 1e6 * spinel * uptake_spinel
        total = yield_rocksalt + yield_spinel
        if not np.isclose(total, float(condition["capacity_umol_g"]), rtol=1e-9, atol=0.0):
            raise ValueError(f"Packet sum disagrees with the fixed capacity for {state['condition']}")
        balance.append({
            "condition": state["condition"],
            "rocksalt_cations_mmol_g": 1000 * rocksalt,
            "spinel_cations_mmol_g": 1000 * spinel,
            "rocksalt_oxygen_uptake_mol_per_mol_cations": uptake_rocksalt,
            "spinel_oxygen_uptake_mol_per_mol_cations": uptake_spinel,
            "rocksalt_capacity_umol_g": yield_rocksalt,
            "spinel_capacity_umol_g": yield_spinel,
            "total_capacity_umol_g": total,
        })
    return balance


def run(data_dir, output):
    inputs = data_dir / "inputs"
    conditions = read_rows(inputs / "conditions.csv")
    balance = packet_balance(conditions, read_rows(inputs / "packet_states_800c.csv"))
    fits = []
    coupled = []
    rates = []
    yields = []
    summary = []
    for row in conditions:
        name = row["condition"]
        metadata = {key: row[key] for key in ("condition", "composition", "x_fe", "temperature_C")}
        capacity = float(row["capacity_umol_g"])
        if capacity <= 0 or not np.isfinite(capacity):
            raise ValueError(f"Invalid fixed capacity for {name}")
        edges, observed, background = bin_trace(inputs / "traces" / f"{name.lower()}.csv")
        start, end = edges[:-1], edges[1:]
        center = (start + end) / 2
        duration = end - start
        traces = {"measured": observed}
        for model in MODELS:
            params, predicted = fit_model(model, start, end, observed, capacity, background)
            fits.append({**metadata, "model": model, "capacity_umol_g": capacity, **params})
            traces[model] = predicted
            if model == "SD":
                coupled.append({
                    **metadata,
                    "a_s_inv": params["a_s_inv"],
                    "b_s_inv": params["b_s_inv"],
                    "delay_s": params["delay_s"],
                    "tau_response_s": params["tau_response_s"],
                    "delay_at_lower_bound": bool(np.isclose(params["delay_s"], 20.0, atol=1e-5, rtol=0)),
                    "tau_at_upper_bound": bool(np.isclose(params["tau_response_s"], 30.0, atol=1e-5, rtol=0)),
                })
        for j, midpoint in enumerate(center):
            record = {
                "condition": name, "bin_start_s": start[j], "bin_end_s": end[j], "bin_mid_s": midpoint,
                "background_rate_umol_g_s": background[j], "measured_rate_umol_g_s": observed[j],
            }
            for model in MODELS:
                record[f"{model}_rate_umol_g_s"] = traces[model][j]
                record[f"{model}_residual_umol_g_s"] = observed[j] - traces[model][j]
            rates.append(record)
        integrals = {key: np.r_[0.0, np.cumsum(trace * duration)] for key, trace in traces.items()}
        for j, time in enumerate(edges):
            record = {"condition": name, "edge_s": time}
            for key, integral in integrals.items():
                record[f"{key}_yield_umol_g"] = integral[j]
            for key in ("measured", "SD"):
                record[f"{key}_capacity_pct"] = 100 * integrals[key][j] / capacity
            yields.append(record)
        stage_yield = float(row["stage_yield_umol_g"])
        summary.append({
            **metadata, "capacity_umol_g": capacity,
            "stage_yield_umol_g": stage_yield,
            "stage_utilization_pct": 100 * stage_yield / capacity,
            "measured_valve_window_umol_g": integrals["measured"][-1],
            "SD_valve_window_umol_g": integrals["SD"][-1],
            "measured_valve_window_pct": 100 * integrals["measured"][-1] / capacity,
            "SD_valve_window_pct": 100 * integrals["SD"][-1] / capacity,
        })
        print(f"Fitted S, D and SD: {name}", flush=True)

    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as work:
        stage = Path(work)
        write_rows(stage / "kinetic_model_comparison.csv", fits)
        write_rows(stage / "coupled_transport_parameters.csv", coupled)
        write_rows(stage / "outlet_rates.csv", rates)
        write_rows(stage / "cumulative_yields.csv", yields)
        write_rows(stage / "yield_summary.csv", summary)
        write_rows(stage / "packet_capacity_800c.csv", balance)
        plot_transients(stage)
        for path in stage.iterdir():
            path.replace(output / path.name)


if __name__ == "__main__":
    parser = ArgumentParser(description="Fit the PCO hydrogen transients.")
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    options = parser.parse_args()
    run(options.data_dir, options.output_dir)
