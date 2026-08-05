"""Port of matlab/deployment/inferScaleFactors.m."""
from __future__ import annotations

import math

from config import ScaleGroup


def _mirror_side_name(name: str, cfg) -> str:
    if name.endswith(cfg.contralateral_suffix.right):
        return name[: -len(cfg.contralateral_suffix.right)] + cfg.contralateral_suffix.left
    return name


def _measure_group_scale(scaled_model, ref_model, grp: ScaleGroup) -> float:
    joint_s = scaled_model.getJointSet().get(grp.measure_joint)
    joint_r = ref_model.getJointSet().get(grp.measure_joint)

    if grp.measure_frame == "parent":
        frame_s, frame_r = joint_s.getParentFrame(), joint_r.getParentFrame()
    elif grp.measure_frame == "child":
        frame_s, frame_r = joint_s.getChildFrame(), joint_r.getChildFrame()
    else:
        raise ValueError(f"measure_frame must be 'parent' or 'child', got {grp.measure_frame}")

    # Keep the intermediate Transform objects bound to variables (not just
    # chained straight into .p()) -- findTransformInBaseFrame() returns a
    # temporary Transform, and .p() returns a Vec3 view INTO it. With no
    # Python reference keeping the Transform alive, it can be garbage
    # collected before the Vec3 is read, silently yielding stale/reused
    # memory instead of raising -- same class of SWIG-lifetime bug as the
    # ScaleTool fix in scaling/scale_model_manual.py, just harder to spot
    # here because it doesn't crash, it just reads back wrong numbers
    # (verified: without this fix, scale factors intermittently came back
    # as exactly 1.0 instead of the model's real recovered scale).
    transform_s = frame_s.findTransformInBaseFrame()
    transform_r = frame_r.findTransformInBaseFrame()
    p_s = transform_s.p()
    p_r = transform_r.p()

    v_s = [p_s.get(0), p_s.get(1), p_s.get(2)]
    v_r = [p_r.get(0), p_r.get(1), p_r.get(2)]

    if grp.axis == "X":
        return v_s[0] / v_r[0]
    if grp.axis == "Y":
        return v_s[1] / v_r[1]
    if grp.axis == "Z":
        return v_s[2] / v_r[2]
    # 'XYZ', isotropic
    norm_s = math.sqrt(sum(v * v for v in v_s))
    norm_r = math.sqrt(sum(v * v for v in v_r))
    return norm_s / norm_r


def infer_scale_factors(scaled_model, ref_model, cfg) -> dict[str, float]:
    """Recovers per-body scale factors from an already-scaled OpenSim model
    by comparing joint-offset geometry against the unscaled ref_model, since
    OpenSim does not persist "this body was scaled by X" as a queryable
    property after scaling -- works regardless of what process produced
    scaled_model (this project's own scale_model_manual.py, standard
    marker-based ScaleTool scaling, or anything else), as long as it's a
    geometrically-scaled variant of the same generic model.

    For each cfg.scale_groups[i], measures the offset of the group's
    measure_joint's measure_frame-side frame from its own body's origin (a
    PhysicalOffsetFrame's position resolved into its body's own frame via
    findTransformInBaseFrame -- a fixed model-definition property, not
    pose-dependent, so no State is needed), in both scaled_model and
    ref_model. The ratio (per-axis for the anisotropic pelvis groups, vector
    norm for the isotropic femur/tibia/foot groups) is the recovered scale
    factor.

    Also computes the mirrored left-side factor for every right-side group
    (name ending in cfg.contralateral_suffix.right) by substituting
    cfg.contralateral_suffix.left into the group's joint/body names, since
    scaled_model's left and right sides need not share the same scale
    factor.

    Returns a dict with one key per right-side cfg.scale_column_order entry
    (e.g. pelvis_X, femur_r, tibia_r, foot_r) plus mirrored left-side keys
    (femur_l, tibia_l, foot_l).
    """
    scaled_model.initSystem()
    ref_model.initSystem()

    scale_factors: dict[str, float] = {}

    for grp in cfg.scale_groups:
        scale_factors[grp.name] = _measure_group_scale(scaled_model, ref_model, grp)

        if grp.name.endswith(cfg.contralateral_suffix.right):
            left_grp = ScaleGroup(
                name=grp.name[: -len(cfg.contralateral_suffix.right)] + cfg.contralateral_suffix.left,
                bodies=[_mirror_side_name(b, cfg) for b in grp.bodies],
                axis=grp.axis,
                measure_joint=_mirror_side_name(grp.measure_joint, cfg),
                measure_frame=grp.measure_frame,
            )
            scale_factors[left_grp.name] = _measure_group_scale(scaled_model, ref_model, left_grp)

    return scale_factors
