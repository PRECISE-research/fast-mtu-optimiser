"""Reimplementation of matlab/vendor/lucas_optimiser/getJointsSpannedByMuscle_os4.m
(Modenese et al. 2015, Apache 2.0 -- see package docstring). Given a muscle,
returns the OpenSim joint names its GeometryPath crosses.
"""
from __future__ import annotations

import opensim as osim


def get_joints_spanned_by_muscle(osim_model: "osim.Model", muscle_name: str) -> list[str]:
    """Walks the muscle's GeometryPath from its distal to proximal
    attachment body, and for each body-to-parent transition finds the
    OpenSim Joint connecting them by matching the joint's child-frame name
    against the current body/frame name (OpenSim's Frames-based schema often
    names a joint's child PhysicalOffsetFrame something like
    "<bodyName>_offset", hence a substring/containment check rather than
    exact equality -- matches the original's `contains(...)` calls).

    Returns joint names for joints that actually have coordinates (0-dof
    joints, e.g. WeldJoint, are walked through silently, matching the
    original's NoDofjointNameSet handling, just without the printed notice).

    Deliberate improvement over the original: if no candidate joint's child
    frame matches at some step (should not happen for a well-formed model),
    this raises a clear error instead of the original's behaviour of
    silently reusing whatever joint the previous loop iteration found.
    """
    muscle = osim_model.getMuscles().get(muscle_name)
    path_point_set = muscle.getGeometryPath().getPathPointSet()

    attach_bodies: list[str] = []
    for i in range(path_point_set.getSize()):
        body_name = path_point_set.get(i).getBodyName()
        if not attach_bodies or attach_bodies[-1] != body_name:
            attach_bodies.append(body_name)

    proximal_body_name = attach_bodies[0]
    body_name = attach_bodies[-1]  # start from the distal attachment

    joint_set = osim_model.getJointSet()
    spanned_joint_name_old = None
    joint_names: list[str] = []

    while proximal_body_name not in body_name:
        spanned_joint = None
        spanned_joint_name = None
        for j in range(joint_set.getSize()):
            candidate = joint_set.get(j)
            if body_name in candidate.getChildFrame().getName():
                spanned_joint = candidate
                spanned_joint_name = candidate.getName()
                break

        if spanned_joint is None:
            raise ValueError(
                f"No joint found with a child frame matching '{body_name}' while "
                f"walking muscle '{muscle_name}''s path toward '{proximal_body_name}'.")

        if spanned_joint_name == spanned_joint_name_old:
            body = spanned_joint.getParentFrame()
        else:
            if spanned_joint.numCoordinates() != 0:
                joint_names.append(spanned_joint_name)
            spanned_joint_name_old = spanned_joint_name
            body = spanned_joint.getParentFrame()

        body_name = body.getName()

    if not joint_names:
        raise ValueError(f"No joint detected for muscle {muscle_name}")

    return joint_names
