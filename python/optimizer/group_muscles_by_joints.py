"""Port of matlab/optimizer/groupMusclesByJoints.m."""
from __future__ import annotations

import math
from dataclasses import dataclass

from opensim_utils.indep_coord import get_indep_coord_and_joint
from opensim_utils.joints_spanned import get_joints_spanned_by_muscle


@dataclass
class MuscleGroup:
    muscle_names: list[str]
    dof_index: list[int]              # ordered global CoordinateSet indices, in the model grouped
    ranges: list[tuple[float, float]]  # per DOF_Index entry, radians
    #: The same coordinates by name. Groups are built on the reference model
    #: and then sampled on target models too, whose CoordinateSet may be
    #: ordered differently (a Theia model inserts knee_rot_r after the knee),
    #: so an index is only meaningful in the model it came from; samplers
    #: look coordinates up by these names.
    dof_names: list[str] | None = None


def group_muscles_by_joints(osim_model, muscle_names: list[str], cfg=None) -> list[MuscleGroup]:
    """Buckets muscles that share an identical *effective* independent-
    coordinate signature into shared grid-sampling groups.

    Replicates -- unchanged -- the DOF resolution logic inside the original
    sampleMuscleQuantities_os4.m (locked coordinates skipped, constrained
    coordinates resolved to their independent coordinate via
    get_indep_coord_and_joint, duplicate independent coordinates collapsed)
    so that grouping never changes which coordinates a muscle is sampled
    over, only how many times the grid is regenerated/evaluated.

    The one deliberate deviation: if cfg.coordinate_range_overrides_deg (a
    dict, coordinate name -> (min, max) in DEGREES) contains an entry for a
    coordinate, that range is used for grid sampling INSTEAD of the model's
    own <range> -- converted to radians here, right before use, to match
    OpenSim's own native units. Coordinates not present in the map use the
    model's own range. Pass cfg=None (or a cfg with an empty
    coordinate_range_overrides_deg) for the original, unmodified behaviour.

    osim_model must already have had initSystem() called (this also calls
    it again, matching the original, which is idempotent).
    """
    range_overrides_deg: dict[str, tuple[float, float]] = {}
    if cfg is not None and getattr(cfg, "coordinate_range_overrides_deg", None):
        range_overrides_deg = cfg.coordinate_range_overrides_deg

    state = osim_model.initSystem()
    coordinate_set = osim_model.getCoordinateSet()

    keys: list[tuple[int, ...]] = []
    key_dof: list[list[int]] = []
    key_ranges: list[list[tuple[float, float]]] = []
    muscle_key_idx: list[int] = [-1] * len(muscle_names)

    for i_mus, muscle_name in enumerate(muscle_names):
        joints_spanned = get_joints_spanned_by_muscle(osim_model, muscle_name)

        dof_index: list[int] = []
        coord_boundaries: list[tuple[float, float]] = []

        for joint_name in joints_spanned:
            joint = osim_model.getJointSet().get(joint_name)
            n_dof = joint.numCoordinates()
            if n_dof == 0:
                continue

            for n_coord in range(n_dof):
                curr_coord = joint.get_coordinates(n_coord)
                curr_coord_name = curr_coord.getName()

                if curr_coord.getLocked(state):
                    continue

                if curr_coord.isConstrained(state) and not curr_coord.getLocked(state):
                    ind_coord_name, _ = get_indep_coord_and_joint(osim_model, curr_coord_name)
                    curr_coord_name = ind_coord_name
                    idx_candidate = coordinate_set.getIndex(curr_coord_name)
                    if idx_candidate in dof_index:
                        continue
                    if coordinate_set.get(curr_coord_name).getLocked(state):
                        continue

                idx = coordinate_set.getIndex(curr_coord_name)
                resolved_coord = coordinate_set.get(idx)

                if curr_coord_name in range_overrides_deg:
                    lo_deg, hi_deg = range_overrides_deg[curr_coord_name]
                    joint_range = (math.radians(lo_deg), math.radians(hi_deg))
                else:
                    joint_range = (resolved_coord.getRangeMin(), resolved_coord.getRangeMax())

                dof_index.append(idx)
                coord_boundaries.append(joint_range)

        if not dof_index:
            raise ValueError(
                f"Muscle {muscle_name} has no effective (unlocked) coordinates -- cannot sample.")

        key = tuple(dof_index)
        if key in keys:
            match_idx = keys.index(key)
        else:
            keys.append(key)
            key_dof.append(dof_index)
            key_ranges.append(coord_boundaries)
            match_idx = len(keys) - 1
        muscle_key_idx[i_mus] = match_idx

    groups: list[MuscleGroup] = []
    for g in range(len(keys)):
        names = [muscle_names[i] for i in range(len(muscle_names)) if muscle_key_idx[i] == g]
        groups.append(MuscleGroup(muscle_names=names, dof_index=key_dof[g], ranges=key_ranges[g],
                                  dof_names=[coordinate_set.get(i).getName() for i in key_dof[g]]))

    return groups
