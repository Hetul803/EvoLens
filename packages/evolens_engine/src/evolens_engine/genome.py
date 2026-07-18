"""Versioned canonical representation of candidate virtual spectral sensors."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from typing import Any

GENOME_VERSION = "evolens-genome/v1"
_FLOAT_DIGITS = 8


def _finite_positive(name: str, value: float, *, allow_zero: bool = False) -> None:
    import math

    if not math.isfinite(value) or value < 0 or (value == 0 and not allow_zero):
        qualifier = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{name} must be finite and {qualifier}")


@dataclass(frozen=True, slots=True)
class Channel:
    center: float
    fwhm: float
    exposure: float = 1.0

    def __post_init__(self) -> None:
        import math

        if not math.isfinite(self.center):
            raise ValueError("center must be finite")
        _finite_positive("fwhm", self.fwhm)
        _finite_positive("exposure", self.exposure)

    @property
    def sigma(self) -> float:
        return self.fwhm / 2.3548200450309493

    def to_dict(self) -> dict[str, float]:
        return {
            "center": round(float(self.center), _FLOAT_DIGITS),
            "fwhm": round(float(self.fwhm), _FLOAT_DIGITS),
            "exposure": round(float(self.exposure), _FLOAT_DIGITS),
        }


@dataclass(frozen=True, slots=True)
class Genome:
    channels: tuple[Channel, ...]
    wavelength_range: tuple[float, float]
    estimator: str = "ridge"
    estimator_config: tuple[tuple[str, Any], ...] = ()
    seed: int = 0
    version: str = GENOME_VERSION

    def __post_init__(self) -> None:
        if not self.channels:
            raise ValueError("a genome requires at least one channel")
        low, high = self.wavelength_range
        if low >= high:
            raise ValueError("wavelength_range must be increasing")
        if not self.estimator:
            raise ValueError("estimator cannot be empty")
        if self.version != GENOME_VERSION:
            raise ValueError(f"unsupported genome version: {self.version}")

    @property
    def channel_count(self) -> int:
        return len(self.channels)

    def canonical(self) -> Genome:
        channels = tuple(
            Channel(
                round(channel.center, _FLOAT_DIGITS),
                round(channel.fwhm, _FLOAT_DIGITS),
                round(channel.exposure, _FLOAT_DIGITS),
            )
            for channel in sorted(
                self.channels, key=lambda item: (item.center, item.fwhm, item.exposure)
            )
        )
        config = tuple(
            sorted(((str(key), value) for key, value in self.estimator_config), key=lambda x: x[0])
        )
        return replace(self, channels=channels, estimator_config=config)

    def to_dict(self) -> dict[str, Any]:
        canonical = self.canonical()
        return {
            "version": canonical.version,
            "channels": [channel.to_dict() for channel in canonical.channels],
            "channel_count": canonical.channel_count,
            "wavelength_range": [
                round(float(value), _FLOAT_DIGITS) for value in canonical.wavelength_range
            ],
            "estimator": canonical.estimator,
            "estimator_config": dict(canonical.estimator_config),
            "seed": int(canonical.seed),
        }

    @property
    def stable_hash(self) -> str:
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Genome:
        channels = tuple(Channel(**item) for item in value["channels"])
        config = tuple(sorted(dict(value.get("estimator_config", {})).items()))
        return cls(
            channels=channels,
            wavelength_range=(
                float(value["wavelength_range"][0]),
                float(value["wavelength_range"][1]),
            ),
            estimator=str(value.get("estimator", "ridge")),
            estimator_config=config,
            seed=int(value.get("seed", 0)),
            version=str(value.get("version", GENOME_VERSION)),
        )
