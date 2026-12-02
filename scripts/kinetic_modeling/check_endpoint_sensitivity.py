import csv
from argparse import ArgumentParser
from pathlib import Path
from collections import defaultdict

parser = ArgumentParser(description="Check the PCO endpoint sensitivity.")
parser.add_argument("--data-dir", required=True, type=Path)
parser.add_argument("--output-dir", required=True, type=Path)
options = parser.parse_args()
base = options.data_dir
options.output_dir.mkdir(parents=True, exist_ok=True)
def load(f):
    with f.open() as stream:
        return list(csv.DictReader(stream))

packets = {r['condition'].split('_800C')[0]: r for r in load(base / 'inputs/packet_states_800c.csv')}
conditions = load(base / 'inputs/conditions.csv')
# Original and alternate pointwise oxygen-capacity coordinates from Table S8.
# The inventories are the reported baseline steam-branch inventories in Table S4.
cases = {
    'Fe_lean_800C': (0.9877, 606.879),
    'Baseline_800C': (0.5811, 951.325),
    'Fe_rich_800C': (0.4532, 1260.761),
    'Fe_lean_1100C': (0.7962, 561.636),
    'Baseline_1100C': (0.5849, 953.217),
    'Fe_rich_1100C': (0.3519, 1188.163),
}
results = []
for c in conditions:
    name = c['condition']
    packet = packets[name.rsplit('_', 1)[0]]
    alternative, inventory = cases[name]
    original = float(c['reduction_depth'])
    capacity = float(c['capacity_umol_g'])
    yield_60 = float(c['stage_yield_umol_g'])
    factor = 1e6 * float(packet['ncat_spinel_mol']) / float(packet['m_ref_g'])
    local = float(packet['spinel_reduced_local_O_per_cation'])
    deep = float(packet['spinel_reduced_deep_O_per_cation'])
    # Apply the same +0.010 mol O/mol cations endpoint perturbation
    # to the separately calculated water-splitting reduction endpoints.
    # With the oxidized states fixed, the reduced-state change sets both deltas.
    delta = factor * ((alternative - original) * (local - deep) - alternative * 0.010)
    new_capacity = capacity + delta
    new_inventory = inventory + delta
    result = dict(condition=name, original_lambda=original, perturbed_lambda=alternative,
                  original_capacity=capacity, perturbed_capacity=new_capacity,
                  capacity_delta=delta, capacity_change_pct=100 * delta / capacity,
                  recoverability_delta_pp=100*(new_capacity/new_inventory-capacity/inventory),
                  utilization_delta_pp=100*yield_60*(1/new_capacity-1/capacity))
    results.append(result)
    print(name, ' '.join(f'{result[k]:.4f}' for k in list(result)[6:]))
for temp in ('800C', '1100C'):
    subset = [r for r in results if r['condition'].endswith('_'+temp)]
    values = [r['perturbed_capacity'] for r in subset]
    assert values == sorted(values)

out = options.output_dir / 'endpoint_steam_sensitivity.csv'
with out.open('w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=list(results[0]))
    writer.writeheader()
    writer.writerows(results)

fits = defaultdict(dict)
for r in load(base/'outputs/kinetic_model_comparison.csv'):
    fits[r['condition']][r['model']] = float(r['rmse_umol_g_s'])
for name, errors in fits.items():
    best = min(errors['S'],errors['D'])
    print(name, 'coupled RMSE improvement over best one-process fit', round(100*(1-errors['SD']/best), 3))

