"""Build tracked, measured public reference results from prepared derivatives."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from evolens_engine import run_evolution

ROOT = Path(__file__).resolve().parents[1]
SHOWCASE_DIR = ROOT / "data" / "showcases"

SHOWCASES: dict[str, dict[str, Any]] = {
    "hypso1-sea-land-cloud": {
        "input": SHOWCASE_DIR / "hypso1-sea-land-cloud-v1.npz",
        "output": SHOWCASE_DIR / "hypso1-sea-land-cloud-showcase.json",
        "config": {
            "task": {
                "task_type": "classification",
                "target_index": 0,
                "target_name": "sea / land / cloud",
                "target_labels": ["sea", "land", "cloud"],
                "primary_metric": "balanced_accuracy",
            },
            "split": {"strategy": "metadata_prescribed", "seed": 5601},
            "seed": 5601,
            "channel_count": 4,
            "profile": "quick",
            "constraints": {
                "fwhm_min": 8.0,
                "fwhm_max": 48.0,
                "min_separation": 6.0,
                "max_pairwise_overlap": 0.8,
                "max_channels": 8,
            },
            "evaluation": {
                "estimator": "extra_trees",
                "noise_level": 0.02,
                "seed": 5601,
                "extra_trees_estimators": 100,
            },
            "evolution": {
                "population_size": 16,
                "generations": 6,
                "seed": 5601,
                "min_channels": 4,
                "max_channels": 4,
            },
            "include_baselines": True,
            "include_robustness": True,
            "include_spatial": True,
            "robustness_trials": 5,
            "random_baseline_repeats": 5,
        },
    },
    "ossl-icraf-isric-visnir": {
        "input": SHOWCASE_DIR / "ossl-icraf-isric-visnir-v1.npz",
        "output": SHOWCASE_DIR / "ossl-icraf-isric-visnir-showcase.json",
        "config": {
            "task": {
                "task_type": "regression",
                "target_index": 0,
                "target_name": "soil organic carbon (weight percent)",
                "primary_metric": "r2",
            },
            "split": {
                "strategy": "group_stratified",
                "validation_fraction": 0.2,
                "test_fraction": 0.2,
                "seed": 5602,
            },
            "seed": 5602,
            "channel_count": 4,
            "profile": "quick",
            "constraints": {
                "fwhm_min": 18.0,
                "fwhm_max": 120.0,
                "min_separation": 20.0,
                "max_pairwise_overlap": 0.8,
                "max_channels": 8,
            },
            "evaluation": {
                "estimator": "extra_trees",
                "noise_level": 0.02,
                "seed": 5602,
                "extra_trees_estimators": 100,
            },
            "evolution": {
                "population_size": 16,
                "generations": 6,
                "seed": 5602,
                "min_channels": 4,
                "max_channels": 4,
            },
            "include_baselines": True,
            "include_robustness": True,
            "include_spatial": False,
            "robustness_trials": 5,
            "random_baseline_repeats": 5,
        },
    },
}


def build(dataset_id: str) -> dict[str, Any]:
    definition = SHOWCASES[dataset_id]
    source = Path(definition["input"])
    destination = Path(definition["output"])
    if not source.is_file():
        raise FileNotFoundError(
            f"prepared derivative is missing: {source.relative_to(ROOT)}; run prepare first"
        )
    started = time.perf_counter()
    result = run_evolution(source, definition["config"])
    duration = time.perf_counter() - started
    result["reference_experiment"] = {
        "kind": "precomputed measured public reference",
        "dataset_registry_id": dataset_id,
        "wall_time_seconds_at_generation": duration,
        "generated_from": str(source.relative_to(ROOT)),
        "rebuild_command": f"make reference-build DATASET={dataset_id}",
        "synthetic": False,
    }
    serialized = json.dumps(
        result,
        sort_keys=True,
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
    )
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(serialized + "\n", encoding="utf-8")
    temporary.replace(destination)
    return {
        "dataset_id": dataset_id,
        "output": str(destination.relative_to(ROOT)),
        "wall_time_seconds": duration,
        "selected": result["post_selection"]["selected"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, choices=sorted(SHOWCASES))
    args = parser.parse_args()
    print(json.dumps(build(args.dataset), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
