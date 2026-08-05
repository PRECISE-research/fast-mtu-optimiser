"""Port of matlab/config/getLegMuscleNames.m."""
from __future__ import annotations

from opensim_utils.joints_spanned import get_joints_spanned_by_muscle


def get_leg_muscle_names(cfg, osim_model) -> list[str]:
    """Muscles this pipeline should process: name ends in cfg.muscle_suffix
    (e.g. '_r') AND spans at least one joint in cfg.joint_column_map, MINUS
    anything listed in cfg.exclude_muscles. The joint check matters for
    models that have torso muscles sharing the same right/left naming
    convention as leg muscles -- e.g. gait2392's ercspn_r/intobl_r/extobl_r
    end in '_r' but only cross the "back" joint, not any leg joint, so a
    name-suffix filter alone would wrongly include them.

    Because this is the single function everything else calls to get the
    muscle list, an exclusion in cfg.exclude_muscles is honoured
    consistently everywhere.
    """
    muscles = osim_model.getMuscles()
    leg_joints = set(cfg.joint_column_map.keys())
    excluded = set(cfg.exclude_muscles)

    muscle_names = []
    for i in range(muscles.getSize()):
        name = muscles.get(i).getName()
        if not name.endswith(cfg.muscle_suffix):
            continue
        if name in excluded:
            continue
        joints_spanned = get_joints_spanned_by_muscle(osim_model, name)
        if leg_joints.intersection(joints_spanned):
            muscle_names.append(name)

    return muscle_names
