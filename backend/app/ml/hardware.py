"""NVML-based GPU resource estimation.

See docs/backend/07-ml-execution-and-hardware.md §7.3 (static VRAM table), §7.6 (Hardware
Verification Stage 5 and measured_vram.json), §7.7 (safety margin) and §7.8 (explicit "basis"
caveat on every estimate). A pairing's number is provisional ("estimated") until Stage 5 measures
it for real on this exact hardware, at which point an entry for it appears in measured_vram.json
and this module starts preferring that over the static table ("measured").
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

try:
    import pynvml

    _NVML_IMPORT_ERROR: Exception | None = None
except Exception as exc:  # pragma: no cover - exercised only when the package truly isn't installed
    pynvml = None  # type: ignore[assignment]
    _NVML_IMPORT_ERROR = exc

from app.config import get_settings

# §7.2 -- the one dev card this product targets today. Used only as a fallback when NVML can't be
# queried live (e.g. inside a container with no GPU passthrough, per docs/backend/08-docker-
# architecture.md §8.2) -- never substituted silently for a real reading when one is available.
FALLBACK_CARD_VRAM_GB = 16.0

# §7.3 -- static, provisional-until-measured VRAM table (adaptation method -> estimated GB).
# Tiers keyed by the upper bound (inclusive) of the base model's parameter count, in billions.
_VRAM_TABLE: list[tuple[float, dict[str, float]]] = [
    (4.0, {"full": 32.0, "lora": 9.0, "qlora": 5.0, "dora": 9.0, "rslora": 9.0}),
    (9.0, {"full": 70.0, "lora": 17.0, "qlora": 7.5, "dora": 17.0, "rslora": 17.0}),
    (14.0, {"full": 999.0, "lora": 12.0, "qlora": 12.0, "dora": 12.0, "rslora": 12.0}),
]

_KNOWN_METHODS = {"full", "lora", "qlora", "dora", "rslora"}

_MEASURED_VRAM_PATH = Path(__file__).with_name("measured_vram.json")


@lru_cache(maxsize=1)
def _load_measured_vram() -> dict[tuple[str, str], float]:
    """Keyed by (base_model_id, adaptation_method). Missing/malformed file -> no measured entries,
    never a crash -- every pairing just stays on the static table until Stage 5 is actually run."""
    try:
        data = json.loads(_MEASURED_VRAM_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {
        (entry["base_model_id"], entry["adaptation_method"]): entry["peak_vram_gb"]
        for entry in data.get("entries", [])
    }


def get_measured_vram_gb(base_model_id: str, adaptation_method: str) -> float | None:
    return _load_measured_vram().get((base_model_id, adaptation_method))


@dataclass
class ResourceEstimate:
    estimated_vram_gb: float
    estimated_duration_minutes: int
    estimated_disk_gb: float
    gpu_compatible: bool
    notes: list[str]
    basis: str = "estimated"


def parse_parameter_count_billions(parameter_count: str) -> float:
    """"7B" -> 7.0, "3.8B" -> 3.8. Raises ValueError on anything else -- a base model with an
    unparseable parameter_count is a real data problem, not something to silently guess at."""
    text = parameter_count.strip().upper()
    if not text.endswith("B"):
        raise ValueError(f"Unrecognized parameter_count format: {parameter_count!r}")
    return float(text[:-1])


def _vram_tier_for(param_b: float) -> dict[str, float]:
    for upper_bound, methods in _VRAM_TABLE:
        if param_b <= upper_bound:
            return methods
    return _VRAM_TABLE[-1][1]


def query_gpu_total_vram_gb() -> tuple[float | None, str | None]:
    """Real NVML read when available; honest (None, reason) when not. Never fabricates a number
    when the GPU can't actually be queried."""
    if pynvml is None:
        return None, f"NVML library not available: {_NVML_IMPORT_ERROR}"
    try:
        pynvml.nvmlInit()
        try:
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            info = pynvml.nvmlDeviceGetMemoryInfo(handle)
            return info.total / (1024**3), None
        finally:
            pynvml.nvmlShutdown()
    except Exception as exc:
        return None, f"NVML query failed: {exc}"


def estimate_resources(
    *,
    parameter_count: str,
    adaptation_method: str,
    sample_count: int | None,
    epochs: int,
    base_model_id: str | None = None,
) -> ResourceEstimate:
    if adaptation_method not in _KNOWN_METHODS:
        raise ValueError(f"Unknown adaptation method: {adaptation_method!r}")

    param_b = parse_parameter_count_billions(parameter_count)
    tier = _vram_tier_for(param_b)

    measured_vram_gb = get_measured_vram_gb(base_model_id, adaptation_method) if base_model_id else None
    basis = "measured" if measured_vram_gb is not None else "estimated"
    estimated_vram_gb = measured_vram_gb if measured_vram_gb is not None else tier[adaptation_method]

    samples = sample_count or 0
    estimated_duration_minutes = round((samples / 1000) * epochs * 6) if samples else 0

    estimated_disk_gb = round(param_b * 2, 1) if adaptation_method == "full" else round(param_b * 0.02, 2)

    settings = get_settings()
    total_vram_gb, nvml_error = query_gpu_total_vram_gb()
    card_vram_gb = total_vram_gb if total_vram_gb is not None else FALLBACK_CARD_VRAM_GB
    gpu_compatible = (estimated_vram_gb + settings.vram_safety_margin_gb) <= card_vram_gb

    if basis == "measured":
        notes = [
            "Peak VRAM measured on this hardware for this exact base model/method pairing "
            "(Hardware Verification Stage 5) -- not a static estimate.",
        ]
    else:
        notes = [
            "Based on a static per-method VRAM table; not yet measured on this hardware for this "
            "exact base model/method pairing -- actual usage may vary.",
        ]
    if nvml_error:
        notes.append(
            f"Live GPU memory could not be read ({nvml_error}); compatibility was checked "
            f"against the known {FALLBACK_CARD_VRAM_GB:.0f}GB card capacity instead of a live reading."
        )
    if gpu_compatible:
        notes.append(
            f"Fits within the {card_vram_gb:.0f}GB GPU (with a {settings.vram_safety_margin_gb:.1f}GB safety margin)."
        )
    else:
        notes.append(
            f"Exceeds the {card_vram_gb:.0f}GB GPU's capacity (with a {settings.vram_safety_margin_gb:.1f}GB "
            "safety margin) -- consider QLoRA or gradient checkpointing."
        )
    if samples == 0:
        notes.append("No dataset selected yet -- duration cannot be estimated until one is chosen.")

    return ResourceEstimate(
        estimated_vram_gb=estimated_vram_gb,
        estimated_duration_minutes=estimated_duration_minutes,
        estimated_disk_gb=estimated_disk_gb,
        gpu_compatible=gpu_compatible,
        notes=notes,
        basis=basis,
    )
