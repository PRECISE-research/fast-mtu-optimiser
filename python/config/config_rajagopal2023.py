"""Python port of matlab/config/config_Rajagopal2023.m -- see that file's
header comment for the full rationale behind every field; identical here,
just renamed to snake_case / Python types. This is the only file that
should need to change to point the Python pipeline at a different model --
see config_gait2392.py for the second worked example.
"""
from __future__ import annotations

from pathlib import Path

from config import Config, ContralateralSuffix, ScaleGroup

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def config_rajagopal2023() -> Config:
    project_root = PROJECT_ROOT

    # --- Scale groups ---------------------------------------------------
    # Each entry is one independently-sampled scale factor. "bodies" lists
    # every OpenSim body it is applied to (isotropically unless "axis"
    # restricts it to a single axis, used only for the anisotropic pelvis).
    # patella_r scales with femur_r (proximal neighbour); talus_r scales with
    # the foot_r group (calcn_r/toes_r) -- keeps the ankle and knee joint
    # centers geometrically consistent with their neighbouring segments.
    #
    # measure_joint/measure_frame: used by deployment/infer_scale_factors.py
    # to *recover* a scale factor from an arbitrary already-scaled model
    # (which doesn't retain "this body was scaled by X" anywhere) by
    # comparing, in the named joint's measure_frame ('parent' or 'child')
    # side, that frame's offset from the scaled body's own origin against the
    # same offset in the unscaled reference model -- ratio (or per-axis ratio
    # for pelvis) = scale factor. Each entry's body is the joint's
    # measure_frame-side body, so the offset is expressed in that body's own
    # frame (via findTransformInBaseFrame).
    scale_groups = [
        ScaleGroup("pelvis_X", ["pelvis"], "X", "hip_r", "parent"),
        ScaleGroup("pelvis_Y", ["pelvis"], "Y", "hip_r", "parent"),
        ScaleGroup("pelvis_Z", ["pelvis"], "Z", "hip_r", "parent"),
        ScaleGroup("femur_r", ["femur_r", "patella_r"], "XYZ", "walker_knee_r", "parent"),
        ScaleGroup("tibia_r", ["tibia_r"], "XYZ", "ankle_r", "parent"),
        ScaleGroup("foot_r", ["calcn_r", "toes_r", "talus_r"], "XYZ", "mtp_r", "parent"),
    ]

    # --- Joint -> relevant scale-column map ------------------------------
    # Used both to group muscles for the vectorized optimizer (Phase 1) and
    # to decide which scale-factor columns are non-zero for each muscle's
    # linear surrogate (Phase 4). A muscle's relevant columns = union of the
    # columns for every joint it spans (from opensim_utils.joints_spanned).
    joint_column_map = {
        "hip_r": ["pelvis_X", "pelvis_Y", "pelvis_Z", "femur_r"],
        "walker_knee_r": ["femur_r", "tibia_r"],
        "patellofemoral_r": ["femur_r", "tibia_r"],
        "ankle_r": ["tibia_r", "foot_r"],
        "subtalar_r": ["tibia_r", "foot_r"],
        "mtp_r": ["tibia_r", "foot_r"],
    }

    scale_column_order = ["pelvis_X", "pelvis_Y", "pelvis_Z", "femur_r", "tibia_r", "foot_r"]

    # --- Sampling ranges --------------------------------------------------
    # Every sample first draws ONE overall "model size" factor from
    # model_size_range -- representing how big this particular (synthetic)
    # person is overall, shared across every body segment in that sample, so
    # a "large" sample scales pelvis/femur/tibia/foot together rather than
    # independently -- then each body segment's FINAL scale factor is
    # modelSize * (a value drawn from that segment's own `ranges` entry). So
    # `ranges` below is RELATIVE to the model-size factor, not an absolute
    # scale-factor range: e.g. with model_size_range=(0.85, 1.15) and
    # pelvis_X range=(0.9, 1.10), a sample with modelSize=0.92 gets a final
    # pelvis_X of 0.92*(0.9, 1.10) = (0.828, 1.012), i.e. drawn from that
    # interval. All 7 values (model size + 6 relative factors) are drawn from
    # one joint Latin Hypercube (scaling/lhs_samples.py), so each is still
    # evenly stratified over its own range.
    model_size_range = (0.85, 1.15)

    ranges = {
        "pelvis_X": (0.9, 1.1),
        "pelvis_Y": (0.9, 1.1),
        "pelvis_Z": (0.85, 1.15),
        "femur_r": (0.85, 1.15),
        "tibia_r": (0.95, 1.15),
        "foot_r": (0.95, 1.15),
    }

    # Per-coordinate joint range-of-motion overrides used by the optimizer's
    # grid sampling (optimizer/group_muscles_by_joints.py), keyed by OpenSim
    # Coordinate name, values in DEGREES (converted to radians internally,
    # right before use, to match OpenSim's own units). A coordinate not
    # listed here uses the model's own <range>. Narrows to a realistic
    # functional gait ROM instead of the model's full theoretical joint
    # limits (which can include extreme end-range poses that are rarely
    # physiologically meaningful and can degrade the optimizer's per-pose
    # muscle-length solve).
    coordinate_range_overrides_deg = {
        "hip_flexion_r": (-30, 100),
        "hip_adduction_r": (-30, 20),
        "hip_rotation_r": (-20, 20),
        "knee_angle_r": (0, 100),
        "ankle_angle_r": (-40, 40),
        "subtalar_angle_r": (-20, 20),
    }

    return Config(
        model_name="Rajagopal2023",
        reference_model_path=str(project_root / "models" / "RajagopalLaiUhlrich2023.osim"),
        output_dir=str(project_root / "Results" / "Rajagopal2023"),
        handsfield_coeff_file=str(
            project_root / "handsfieldCoefficients" / "handsfieldRegressionCoefficients_Rajagopal.xlsx"),
        muscle_suffix="_r",
        # Right-leg muscle names to keep out of the optimiser (by their '_r'
        # name) -- excluded from training data generation, fitting, AND
        # optimised_model_mtu.py's opt_mtu (both legs). Strength scaling
        # still covers them (strength.muscle_names_with_handsfield_row).
        exclude_muscles=["edl_r", "ehl_r", "fdl_r", "fhl_r"],
        scale_groups=scale_groups,
        contralateral_suffix=ContralateralSuffix(right="_r", left="_l"),
        joint_column_map=joint_column_map,
        scale_column_order=scale_column_order,
        model_size_range=model_size_range,
        ranges=ranges,
        # Order in which sampled columns are written to the sample log /
        # discrete variable tables.
        sample_column_order=scale_column_order,
        coordinate_range_overrides_deg=coordinate_range_overrides_deg,
        N=100,
        rng_seed=42,
        N_eval=12,  # matches original runLucasOptimizer.m default
        keep_intermediate_models=False,
        # Caps the ProcessPoolExecutor run_training_pipeline.py uses. Each
        # worker is a full separate Python process (own opensim import, own
        # Model loads per sample) -- peak memory scales roughly with worker
        # count. None -> ProcessPoolExecutor's own default (os.cpu_count()).
        max_workers=None,
    )
