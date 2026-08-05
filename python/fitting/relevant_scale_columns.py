"""Port of matlab/fitting/getRelevantScaleColumns.m."""
from __future__ import annotations

from opensim_utils.joints_spanned import get_joints_spanned_by_muscle


def get_relevant_scale_columns(cfg, ref_model, muscle_name: str) -> list[str]:
    """Which of cfg.scale_column_order matter for muscle_name's linear
    surrogate = union of cfg.joint_column_map[joint] over every joint the
    muscle spans. E.g. glmax1_r spans only hip_r ->
    {pelvis_X,pelvis_Y,pelvis_Z,femur_r}; bflh_r spans hip_r and
    walker_knee_r -> union adds tibia_r.
    """
    joint_name_set = get_joints_spanned_by_muscle(ref_model, muscle_name)

    cols: list[str] = []
    for joint_name in joint_name_set:
        if joint_name in cfg.joint_column_map:
            for c in cfg.joint_column_map[joint_name]:
                if c not in cols:
                    cols.append(c)

    # keep in canonical cfg.scale_column_order order rather than discovery order
    return [c for c in cfg.scale_column_order if c in cols]
