"""Port of matlab/optimizer/optimMuscleParams_cached.m."""
from __future__ import annotations

import numpy as np
import opensim as osim
from scipy.optimize import nnls

from optimizer.sample_grouped_quantities import sample_grouped_muscle_quantities


def optim_muscle_params_cached(ref_cache, targ_model_path: str):
    """Drop-in Python equivalent of the original
    optim_algorithm/optimMuscleParams_os4.m that reuses a ref_cache built
    once by build_reference_cache.py instead of recomputing the (identical,
    every time) reference-model sampling per call.

    Per muscle this reproduces the original's linear solve and
    negative-value fallback (nnls, then the two-stage proportional-tendon
    fallback) exactly -- same A, b, x.

    Returns the scaled osim.Model (OptimalFiberLength/TendonSlackLength
    updated in-place; caller is responsible for model.printToXML(...) if a file
    is wanted) and a sim_info dict with per-muscle diagnostics.
    """
    scaled_model = osim.Model(targ_model_path)
    targ_state = scaled_model.initSystem()
    targ_muscles = scaled_model.getMuscles()

    sim_info = {
        "colheader": [], "LmOptLts_ref": [], "LmOptLts_opt": [],
        "varPercLmOptLts": [], "sampledEvalPoints": [], "usedEvalPoints": [], "fval": [],
    }

    for group in ref_cache.groups:
        mtl_targ_all = sample_grouped_muscle_quantities(
            scaled_model, targ_state, group, ref_cache.n_eval, "MTL")

        for muscle_name in group.muscle_names:
            ref = ref_cache.per_muscle[muscle_name]

            M = mtl_targ_all[muscle_name]
            eval_tot_points = M.shape[0]
            mtl_targ = M[ref.ok_list, 0]
            eval_ok_points = mtl_targ.shape[0]

            A = np.column_stack([ref.lfib_norm_on_ten_ref, ref.lten_norm_ref])
            b = mtl_targ

            x, *_ = np.linalg.lstsq(A, b, rcond=None)
            if x.min() <= 0:
                x, _ = nnls(A, b)
                if x.min() <= 0:
                    lten_fraction = ref.lten_ref / ref.mtl_ref
                    lten_targ = lten_fraction * mtl_targ
                    A1 = ref.lfib_norm_on_ten_ref
                    b1 = mtl_targ - lten_targ
                    x1 = np.linalg.lstsq(A1.reshape(-1, 1), b1, rcond=None)[0][0]
                    b2 = mtl_targ - A1 * x1
                    A2 = ref.lten_norm_ref
                    x2 = np.linalg.lstsq(A2.reshape(-1, 1), b2, rcond=None)[0][0]
                    x = np.array([x1, x2])

            fval = float(np.linalg.norm(A @ x - b) ** 2)

            curr_mus_scaled = targ_muscles.get(muscle_name)
            curr_mus_scaled.setOptimalFiberLength(float(x[0]))
            curr_mus_scaled.setTendonSlackLength(float(x[1]))

            sim_info["colheader"].append(muscle_name)
            sim_info["LmOptLts_ref"].append(tuple(ref.lm_opt_lts))
            sim_info["LmOptLts_opt"].append((float(x[0]), float(x[1])))
            sim_info["varPercLmOptLts"].append(tuple(
                100 * abs(r - xx) / abs(r) for r, xx in zip(ref.lm_opt_lts, x)))
            sim_info["sampledEvalPoints"].append(int(eval_ok_points))
            sim_info["usedEvalPoints"].append(int(eval_tot_points))
            sim_info["fval"].append(fval)

    return scaled_model, sim_info
