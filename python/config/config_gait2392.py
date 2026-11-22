"""Python port of matlab/config/config_gait2392.m -- gait2392 counterpart to
config_rajagopal2023.py, demonstrating the pipeline generalizes to a second
model. NOT run/trained in this repo yet (Rajagopal2023 runs first). Only
this file differs from config_rajagopal2023.py.

Differences from Rajagopal2023 worth flagging before this is ever run:
- gait2392 has no patella body/patellofemoral joint (Rajagopal's knee is
  split into walker_knee_r + patellofemoral_r; gait2392's is a single
  knee_r joint) -- so femur_r's scale_group here has no patella_r to lump
  in, and joint_column_map has no patellofemoral_r entry.
- gait2392's Handsfield coefficient file
  (handsfieldRegressionCoefficients.xlsx) has muscle names with stray
  literal quote characters embedded in the cell text (e.g.
  "''glut_med1_r''") -- confirmed by direct inspection.
  strength/scale_strength_handsfield.py's name-cleaning strips these, so no
  change needed there, but this is why exact-match lookups would otherwise
  fail.
- gait2392 has torso muscles (ercspn_r/l, intobl_r/l, extobl_r/l) that also
  end in '_r'/'_l' -- config/leg_muscles.py's joint-based filter (not just
  name suffix) is what correctly excludes these; a name-suffix-only filter
  would not.
- Muscle naming differs entirely from Rajagopal (e.g. glut_med1_r vs
  glmed1_r, add_mag1/2/3_r vs addmagDist/Isch/Mid/Prox_r -- gait2392 has 3
  adductor magnus segments where Rajagopal has 4) -- irrelevant to this
  pipeline since nothing here hardcodes muscle names, but worth knowing if
  spot-checking output against Rajagopal's.
"""
from __future__ import annotations

from config import Config, ContralateralSuffix, ScaleGroup
from config.config_rajagopal2023 import PROJECT_ROOT


def config_gait2392() -> Config:
    project_root = PROJECT_ROOT

    # measure_joint/measure_frame: see config_rajagopal2023.py -- same idea,
    # but gait2392's knee joint is named 'knee_r' (a single joint), not
    # 'walker_knee_r' + separate 'patellofemoral_r' as in Rajagopal2023.
    scale_groups = [
        ScaleGroup("pelvis_X", ["pelvis"], "X", "hip_r", "parent"),
        ScaleGroup("pelvis_Y", ["pelvis"], "Y", "hip_r", "parent"),
        ScaleGroup("pelvis_Z", ["pelvis"], "Z", "hip_r", "parent"),
        ScaleGroup("femur_r", ["femur_r"], "XYZ", "knee_r", "parent"),
        ScaleGroup("tibia_r", ["tibia_r"], "XYZ", "ankle_r", "parent"),
        ScaleGroup("foot_r", ["calcn_r", "toes_r", "talus_r"], "XYZ", "mtp_r", "parent"),
    ]

    joint_column_map = {
        "hip_r": ["pelvis_X", "pelvis_Y", "pelvis_Z", "femur_r"],
        "knee_r": ["femur_r", "tibia_r"],
        "ankle_r": ["tibia_r", "foot_r"],
        "subtalar_r": ["tibia_r", "foot_r"],
        "mtp_r": ["tibia_r", "foot_r"],
    }

    scale_column_order = ["pelvis_X", "pelvis_Y", "pelvis_Z", "femur_r", "tibia_r", "foot_r"]

    # Height/Mass are NOT sampled here -- see config_rajagopal2023.py's
    # comment: strength scaling is applied directly
    # (strength/scale_strength_handsfield.py via
    # deployment/optimised_model_mtu.py), not fit as a regression.
    #
    # `ranges` here is RELATIVE to model_size_range, not absolute -- see
    # config_rajagopal2023.py's comment for the full explanation. Final
    # scale factor per body = modelSize * (value drawn from that body's
    # `ranges` entry).
    model_size_range = (0.85, 1.15)

    ranges = {
        "pelvis_X": (0.80, 1.20),
        "pelvis_Y": (0.80, 1.20),
        "pelvis_Z": (0.80, 1.20),
        "femur_r": (0.80, 1.20),
        "tibia_r": (0.80, 1.20),
        "foot_r": (0.80, 1.20),
    }

    return Config(
        model_name="gait2392",
        reference_model_path=str(project_root / "models" / "gait2392.osim"),
        output_dir=str(project_root / "Results" / "gait2392"),
        handsfield_coeff_file=str(
            project_root / "handsfieldCoefficients" / "handsfieldRegressionCoefficients.xlsx"),
        muscle_suffix="_r",
        exclude_muscles=[],
        scale_groups=scale_groups,
        contralateral_suffix=ContralateralSuffix(right="_r", left="_l"),
        joint_column_map=joint_column_map,
        scale_column_order=scale_column_order,
        model_size_range=model_size_range,
        ranges=ranges,
        sample_column_order=scale_column_order,
        # See config_rajagopal2023.py -- values in DEGREES, empty by default
        # (use every coordinate's own model-defined range). gait2392's knee
        # has only 'knee_r' (not 'walker_knee_r'/'knee_angle_r_beta' like
        # Rajagopal2023).
        coordinate_range_overrides_deg={},
        N=100,
        rng_seed=42,
        N_eval=12,
        keep_intermediate_models=False,
        max_workers=None,
    )
