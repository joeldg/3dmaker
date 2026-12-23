"""Named, adjustable dimensions for a part."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from types import SimpleNamespace


@dataclass(frozen=True)
class Dim:
    """One adjustable number. `source` says where it came from:
    calipers, gauge, photo, datasheet, guess, or design."""
    value: float
    label: str = ""
    min: float = 0.0
    max: float = 500.0
    step: float = 0.1
    unit: str = "mm"
    source: str = "design"
    note: str = ""


class ParamError(ValueError):
    pass


def resolve(dims: dict[str, Dim], overrides: dict | None) -> dict[str, float]:
    """Defaults plus overrides, refusing unknown names and out-of-range values."""
    values = {name: float(d.value) for name, d in dims.items()}
    for name, raw in (overrides or {}).items():
        if name not in dims:
            raise ParamError(f"This part has no dimension called '{name}'.")
        d = dims[name]
        label = d.label or name
        try:
            v = float(raw)
        except (TypeError, ValueError):
            raise ParamError(f"{label} must be a number.") from None
        if not math.isfinite(v) or not d.min <= v <= d.max:
            raise ParamError(f"{label} must be between {d.min:g} and {d.max:g} {d.unit}.")
        values[name] = v
    return values


def namespace(values: dict[str, float]) -> SimpleNamespace:
    return SimpleNamespace(**values)


def describe(dims: dict[str, Dim], values: dict[str, float]) -> list[dict]:
    return [{"name": n, **asdict(d), "label": d.label or n, "current": values[n]} for n, d in dims.items()]
