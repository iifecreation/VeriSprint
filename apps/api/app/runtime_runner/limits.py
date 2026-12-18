"""Per-job resource limits (ADR-0009). The runner fleet enforces them; the API caps what may be asked for."""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Limits:
    vcpus: int
    memory_mb: int
    disk_mb: int
    wall_clock_seconds: int

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


DEFAULT_LIMITS = Limits(vcpus=2, memory_mb=4096, disk_mb=10_240, wall_clock_seconds=900)
MAX_LIMITS = Limits(vcpus=4, memory_mb=8192, disk_mb=20_480, wall_clock_seconds=2700)
MIN_LIMITS = Limits(vcpus=1, memory_mb=512, disk_mb=1024, wall_clock_seconds=30)
# Extra time after the wall clock before the worker and reaper stop waiting for
# the fleet's own watchdog and force cancellation and teardown.
GRACE_SECONDS = 120


class LimitError(ValueError):
    pass


def resolve_limits(requested: dict[str, int] | None) -> Limits:
    """Fill defaults and refuse anything outside [MIN, MAX]. Unknown keys are refused."""
    requested = dict(requested or {})
    unknown = set(requested) - set(DEFAULT_LIMITS.as_dict())
    if unknown:
        raise LimitError(f"Unknown limit(s): {', '.join(sorted(unknown))}.")
    values = DEFAULT_LIMITS.as_dict() | requested
    for name, value in values.items():
        if not isinstance(value, int) or isinstance(value, bool):
            raise LimitError(f"{name} must be an integer.")
        lo, hi = getattr(MIN_LIMITS, name), getattr(MAX_LIMITS, name)
        if not lo <= value <= hi:
            raise LimitError(f"{name} must be between {lo} and {hi}; got {value}.")
    return Limits(**values)
