"""Config for the Catelli high-hip-flexion model
(models/Catelli.osim, sourced from Theia2Sim's GenericOpenSimModels).

Catelli's lower-limb skeleton (bodies, joints, muscle set, and even the
joint offset-frame geometry) is essentially identical to
RajagopalLaiUhlrich2023 -- same scale_groups/joint_column_map structure
applies unchanged. The two differences from config_rajagopal2023.py:

1. This model's hip and knee joints have a deliberately much wider native
   range of motion (hip_flexion_r: -30..138 deg; knee_angle_r: 0..145 deg,
   vs ~100 deg in the Rajagopal config's override) -- it exists
   specifically to support high-flexion poses, so
   coordinate_range_overrides_deg is left empty here to sample the model's
   own full native ranges rather than narrowing them away.
2. reference_model_path / output_dir point at Catelli instead of
   Rajagopal2023; handsfield_coeff_file is reused as-is since Catelli's
   muscle names are identical to Rajagopal's.

N=20 here (vs 100 in the Rajagopal config) is a smaller pilot batch to
validate the config and fit quality before committing to a larger run --
raise it once you're happy with the pilot's R2/residuals.
"""
from __future__ import annotations

from config import Config, ContralateralSuffix, ScaleGroup
from config.config_rajagopal2023 import PROJECT_ROOT


def config_catelli() -> Config:
    project_root = PROJECT_ROOT

    scale_groups = [
        ScaleGroup("pelvis_X", ["pelvis"], "X", "hip_r", "parent"),
        ScaleGroup("pelvis_Y", ["pelvis"], "Y", "hip_r", "parent"),
        ScaleGroup("pelvis_Z", ["pelvis"], "Z", "hip_r", "parent"),
        ScaleGroup("femur_r", ["femur_r", "patella_r"], "XYZ", "walker_knee_r", "parent"),
        ScaleGroup("tibia_r", ["tibia_r"], "XYZ", "ankle_r", "parent"),
        ScaleGroup("foot_r", ["calcn_r", "toes_r", "talus_r"], "XYZ", "mtp_r", "parent"),
    ]

    joint_column_map = {
        "hip_r": ["pelvis_X", "pelvis_Y", "pelvis_Z", "femur_r"],
        "walker_knee_r": ["femur_r", "tibia_r"],
        "patellofemoral_r": ["femur_r", "tibia_r"],
        "ankle_r": ["tibia_r", "foot_r"],
        "subtalar_r": ["tibia_r", "foot_r"],
        "mtp_r": ["tibia_r", "foot_r"],
    }

    scale_column_order = ["pelvis_X", "pelvis_Y", "pelvis_Z", "femur_r", "tibia_r", "foot_r"]

    model_size_range = (0.85, 1.15)

    ranges = {
        "pelvis_X": (0.9, 1.1),
        "pelvis_Y": (0.9, 1.1),
        "pelvis_Z": (0.85, 1.15),
        "femur_r": (0.85, 1.15),
        "tibia_r": (0.95, 1.15),
        "foot_r": (0.95, 1.15),
    }

    return Config(
        model_name="Catelli",
        reference_model_path=str(project_root / "models" / "Catelli.osim"),
        output_dir=str(project_root / "Results" / "Catelli"),
        handsfield_coeff_file=str(
            project_root / "handsfieldCoefficients" / "handsfieldRegressionCoefficients_Rajagopal.xlsx"),
        muscle_suffix="_r",
        exclude_muscles=["edl_r", "ehl_r", "fdl_r", "fhl_r"],
        scale_groups=scale_groups,
        contralateral_suffix=ContralateralSuffix(right="_r", left="_l"),
        joint_column_map=joint_column_map,
        scale_column_order=scale_column_order,
        model_size_range=model_size_range,
        ranges=ranges,
        sample_column_order=scale_column_order,
        # Empty: use every coordinate's own native range (see module
        # docstring -- this model exists specifically for high hip flexion).
        coordinate_range_overrides_deg={},
        N=20,
        rng_seed=42,
        N_eval=12,
        keep_intermediate_models=False,
        max_workers=12,
    )
