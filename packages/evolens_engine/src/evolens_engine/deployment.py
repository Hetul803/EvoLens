"""Truthful local deployment measurements and future hardware extension contracts."""

from __future__ import annotations

import io
import platform
import time
from dataclasses import asdict, dataclass
from typing import Any, Protocol

import joblib
import numpy as np
from sklearn.base import BaseEstimator

from .datasets import SpectralDataset
from .genome import Genome
from .sensor import integrate_spectra
from .tasks import TaskSpec


class HardwareProfileProvider(Protocol):
    """Future provider boundary; the current prototype supplies no hardware claims."""

    def describe_constraints(self) -> dict[str, Any]: ...


@dataclass(frozen=True, slots=True)
class DeploymentProfile:
    task_type: str
    channel_count: int
    input_shape: list[int]
    preprocessing_steps: list[str]
    estimator_type: str
    serialized_model_format: str
    serialized_model_size_bytes: int
    measured_batch_size: int
    measured_host_cpu: str
    median_inference_latency: float
    p95_inference_latency: float
    latency_unit: str
    preprocessing_median_latency: float
    preprocessing_p95_latency: float
    estimated_runtime_memory_bytes: int
    peak_memory_if_measurable: int | None
    quantization_status: str
    portability_status: str
    unsupported_hardware_claims: list[str]
    benchmark_notice: str = "Local benchmark, not a guarantee for embedded hardware"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _latencies(operation: Any, *, repeats: int) -> tuple[float, float]:
    operation()
    values = []
    for _ in range(repeats):
        started = time.perf_counter_ns()
        operation()
        values.append((time.perf_counter_ns() - started) / 1_000_000)
    return float(np.median(values)), float(np.percentile(values, 95))


def measure_deployment_profile(
    dataset: SpectralDataset,
    task: TaskSpec,
    genome: Genome,
    model: BaseEstimator,
    sample_indices: np.ndarray,
    *,
    maximum_batch_size: int = 256,
    repeats: int = 25,
) -> DeploymentProfile:
    """Measure preprocessing and estimator prediction on the current host CPU."""

    if repeats < 5:
        raise ValueError("deployment timing requires at least five repetitions")
    indices = np.asarray(sample_indices, dtype=np.int64)[:maximum_batch_size]
    if indices.size == 0:
        raise ValueError("deployment timing requires at least one sample")
    source_batch = np.ascontiguousarray(dataset.X[indices])

    def preprocess() -> np.ndarray:
        return integrate_spectra(source_batch, dataset.wavelengths, genome)

    model_batch = np.ascontiguousarray(preprocess())
    preprocessing_median, preprocessing_p95 = _latencies(preprocess, repeats=repeats)
    inference_median, inference_p95 = _latencies(
        lambda: model.predict(model_batch), repeats=repeats
    )
    serialized = io.BytesIO()
    joblib.dump(model, serialized, compress=0)
    model_size = serialized.tell()
    estimated_memory = model_size + source_batch.nbytes + model_batch.nbytes
    estimator = (
        type(model.named_steps["estimator"]).__name__
        if hasattr(model, "named_steps") and "estimator" in model.named_steps
        else type(model).__name__
    )
    host = platform.processor().strip() or platform.machine()
    return DeploymentProfile(
        task_type=task.task_type,
        channel_count=genome.channel_count,
        input_shape=[int(indices.size), genome.channel_count],
        preprocessing_steps=[
            "Gaussian weighted spectral integration",
            "StandardScaler fitted on development data"
            if hasattr(model, "named_steps") and "scale" in model.named_steps
            else "No learned feature scaling",
        ],
        estimator_type=estimator,
        serialized_model_format="joblib measurement only — executable model not exported",
        serialized_model_size_bytes=int(model_size),
        measured_batch_size=int(indices.size),
        measured_host_cpu=f"{host}; {platform.platform()}",
        median_inference_latency=inference_median,
        p95_inference_latency=inference_p95,
        latency_unit="milliseconds per measured batch",
        preprocessing_median_latency=preprocessing_median,
        preprocessing_p95_latency=preprocessing_p95,
        estimated_runtime_memory_bytes=int(estimated_memory),
        peak_memory_if_measurable=None,
        quantization_status="not performed",
        portability_status=(
            "Portable JSON sensor specification and examples; trusted-environment model "
            "refit required"
        ),
        unsupported_hardware_claims=[
            "No embedded-device latency, memory, energy, or deadline guarantee",
            "No detector, filter, microcontroller, accelerator, or ONNX compatibility claim",
            "No physical calibration, fabrication, environmental, or field validation claim",
        ],
    )
