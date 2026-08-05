"""Port of matlab/optimizer/buildReferenceCache.m."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import opensim as osim

from config.leg_muscles import get_leg_muscle_names
from optimizer.group_muscles_by_joints import group_muscles_by_joints
from optimizer.sample_grouped_quantities import sample_grouped_muscle_quantities


@dataclass
class MuscleRefCache:
    ok_list: np.ndarray                 # bool mask into the N_eval^ndof grid
    lfib_norm_on_ten_ref: np.ndarray
    lten_norm_ref: np.ndarray
    lten_ref: np.ndarray
    mtl_ref: np.ndarray
    lm_opt_lts: tuple[float, float]      # (OptimalFiberLength, TendonSlackLength)
    pen_angle_opt: float
    n_total_points: int


@dataclass
class ReferenceCache:
    groups: list
    per_muscle: dict[str, MuscleRefCache]
    n_eval: int


def build_reference_cache(cfg) -> ReferenceCache:
    """Runs the expensive reference-model muscle sampling exactly ONCE for
    the whole batch (instead of once per scaled model), since the reference
    model never changes across samples. Reuses group_muscles_by_joints +
    sample_grouped_muscle_quantities so muscles sharing a joint/DOF
    signature share one grid pass. Reproduces -- unchanged -- the per-muscle
    post-processing from the original optimMuscleParams_os4.m (okList
    filter, LfibNormOnTen_ref, LtenNorm_ref, template LmOptLts/PenAngleOpt)
    so optim_muscle_params_cached.py can reproduce that function's math
    exactly, just without recomputing the reference side.
    """
    ref_model = osim.Model(cfg.reference_model_path)
    current_state = ref_model.initSystem()

    muscles = ref_model.getMuscles()
    muscle_names = get_leg_muscle_names(cfg, ref_model)

    groups = group_muscles_by_joints(ref_model, muscle_names, cfg)

    limit_pen_angle = math.acos(0.1)
    per_muscle: dict[str, MuscleRefCache] = {}

    for group in groups:
        mus_ref = sample_grouped_muscle_quantities(ref_model, current_state, group, cfg.N_eval, "all")

        for muscle_name in group.muscle_names:
            curr_mus = muscles.get(muscle_name)

            lm_opt_lts = (curr_mus.getOptimalFiberLength(), curr_mus.getTendonSlackLength())
            pen_angle_opt = curr_mus.getPennationAngleAtOptimalFiberLength()

            lfib_norm_min = math.sin(pen_angle_opt) / math.sin(limit_pen_angle)
            if lfib_norm_min < 0.5:
                lfib_norm_min = 0.5

            M = mus_ref[muscle_name]  # columns: [MTL, LfibNorm, Lten, Ffib, PenAngle]
            lfib_norm_ref_all = M[:, 1]
            ok_list = lfib_norm_ref_all > lfib_norm_min

            lfib_norm_ref = M[ok_list, 1]
            lten_ref = M[ok_list, 2]
            lten_norm_ref = lten_ref / lm_opt_lts[1]
            mtl_ref = M[ok_list, 0]
            pen_angle_ref = M[ok_list, 4]
            lfib_norm_on_ten_ref = lfib_norm_ref * np.cos(pen_angle_ref)

            per_muscle[muscle_name] = MuscleRefCache(
                ok_list=ok_list,
                lfib_norm_on_ten_ref=lfib_norm_on_ten_ref,
                lten_norm_ref=lten_norm_ref,
                lten_ref=lten_ref,
                mtl_ref=mtl_ref,
                lm_opt_lts=lm_opt_lts,
                pen_angle_opt=pen_angle_opt,
                n_total_points=M.shape[0],
            )

    return ReferenceCache(groups=groups, per_muscle=per_muscle, n_eval=cfg.N_eval)
