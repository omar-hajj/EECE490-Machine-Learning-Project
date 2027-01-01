"""Did the models learn the simulated buildings by heart, or lean on one kind of them?

1. Error on the simulated buildings used for training against error on new
   ones drawn with another seed. A large gap would mean memorising.
2. The error on real validation months when one of the eight families is
   left out of the simulation. A large change would mean depending on it.
"""

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from ..data.simulation import BUILDINGS, FAMILIES, SEED, simulated_training
from ..models.combined_training import MONTHS, Data
from ..models.global_model import ALGORITHMS, LABELS, SIMULATED, GlobalModel
from .simulated_data import load_policy, score_period

NEW_SEED = SEED + 1000  # not used by any training run
_CACHE = {}


def _mean(values):
    return math.fsum(values) / len(values)


def scaled_error(model, rows):
    import numpy as np
    table, targets = rows
    return float(100 * np.abs(targets - model.predict_scaled(table)).mean() / np.abs(targets).mean())


def _job(inputs, policy_path, algorithm, site, left_out):
    from threadpoolctl import threadpool_limits

    if "data" not in _CACHE:
        _CACHE["data"] = Data(*inputs)
    if left_out not in _CACHE:
        _CACHE[left_out] = simulated_training(families=tuple(f for f in FAMILIES if f != left_out))
    start, end = MONTHS[site]["validation"]
    with threadpool_limits(limits=4):
        training = _CACHE["data"].training(start, simulation_seed=None)
        training[SIMULATED] = _CACHE[left_out]
        model = GlobalModel.fit(training, algorithm)
        record = {"algorithm": algorithm, "site": site, "left_out": left_out,
                  **score_period(_CACHE["data"], site, start, end, model, load_policy(policy_path))}
        if left_out is None:
            if "new" not in _CACHE:
                _CACHE["new"] = simulated_training(buildings=BUILDINGS // 2, seed=NEW_SEED)
            record.update(seen_pct=scaled_error(model, _CACHE[None]), unseen_pct=scaled_error(model, _CACHE["new"]))
    return record


def summary_markdown(records):
    mean = lambda name, **match: _mean([r[name] for r in records if all(
        r[k] == x for k, x in match.items())])
    lines = ["# Overfitting check of the simulated buildings", "",
             "| Model | Error on training simulated buildings | On new ones |", "| --- | ---: | ---: |"]
    lines += [f"| {LABELS[a]} | {mean('seen_pct', algorithm=a, left_out=None):.1f}% | "
              f"{mean('unseen_pct', algorithm=a, left_out=None):.1f}% |" for a in ALGORITHMS]
    lines += ["", "Mean error (nMAE) / band F1 on three real validation months:", "",
              "| Family left out | " + " | ".join(LABELS[a] for a in ALGORITHMS) + " |", "| --- | ---: | ---: | ---: |"]
    for family in (None, *FAMILIES):
        cells = (f"{mean('nmae_pct', algorithm=a, left_out=family):.1f}% / "
                 f"{100 * mean('band_f1', algorithm=a, left_out=family):.1f}%" for a in ALGORITHMS)
        lines.append(f"| {family or 'none'} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main():
    from joblib import Parallel, delayed

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, default=Path("../Data for EECE 490 Project.zip"))
    parser.add_argument("--data-dir", type=Path, default=Path("../Data for EECE 490 Project"))
    parser.add_argument("--souraya-csv", type=Path, default=Path("outputs/new_sites/souraya_hourly.csv"))
    parser.add_argument("--policy", type=Path, default=Path("config/azm_generators.json"))
    parser.add_argument("--jobs", type=int, default=3, help="Parallel fits; each needs about 2 GB of memory")
    parser.add_argument("--output", type=Path, default=Path("results/simulation_overfitting.json"))
    args = parser.parse_args()
    inputs = (args.archive, args.data_dir, args.souraya_csv)
    records = Parallel(n_jobs=args.jobs, verbose=5)(
        delayed(_job)(inputs, args.policy, algorithm, site, left_out)
        for left_out in (None, *FAMILIES) for algorithm in ALGORITHMS for site in MONTHS)
    args.output.write_text(json.dumps({"description": __doc__, "run_time_utc": datetime.now(timezone.utc).isoformat(),
                                       "records": records}, indent=2), encoding="utf-8")
    print(summary_markdown(records))


if __name__ == "__main__":
    main()
