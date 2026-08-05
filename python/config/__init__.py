"""Config dataclasses for the MTU discrete-surrogates Python pipeline.

Mirrors the MATLAB ``cfg`` struct built by matlab/config/config_<model>.m --
see config_rajagopal2023.py / config_gait2392.py for the per-model values,
and the top-level README.md's "cfg fields to set" section for what each
field means (identical semantics here, just snake_case names and Python
types: containers.Map -> dict, cell arrays -> list).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ScaleGroup:
    """One independently-sampled scale factor. See config_rajagopal2023.py's
    module docstring for the full explanation of every field (identical to
    the MATLAB cfg.scaleGroups(i) struct)."""

    name: str
    bodies: list[str]
    axis: str  # 'X', 'Y', 'Z' (anisotropic single axis), or 'XYZ' (isotropic)
    measure_joint: str
    measure_frame: str  # 'parent' or 'child'


@dataclass
class ContralateralSuffix:
    right: str
    left: str


@dataclass
class Config:
    model_name: str
    reference_model_path: str
    output_dir: str
    handsfield_coeff_file: str
    muscle_suffix: str
    scale_groups: list[ScaleGroup]
    contralateral_suffix: ContralateralSuffix
    joint_column_map: dict[str, list[str]]
    scale_column_order: list[str]
    model_size_range: tuple[float, float]
    ranges: dict[str, tuple[float, float]]
    sample_column_order: list[str]
    exclude_muscles: list[str] = field(default_factory=list)
    coordinate_range_overrides_deg: dict[str, tuple[float, float]] = field(default_factory=dict)
    N: int = 100
    rng_seed: int = 42
    N_eval: int = 12
    keep_intermediate_models: bool = False
    max_workers: int | None = None
