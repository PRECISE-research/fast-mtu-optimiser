"""Port of matlab/extraction/extractMuscleParams.m."""
from __future__ import annotations


def extract_muscle_params(ref_cache, final_model, muscle_names: list[str]) -> dict[str, float]:
    """One-row dict of per-muscle discrete outputs for a single
    (scaled -> optimized) sample:
      <muscle>_Fopt   OptimalFiberLength (m, native OpenSim units) from final_model
      <muscle>_Tsl    TendonSlackLength (m) from final_model
      <muscle>_Angle  PennationAngleAtOptimalFiberLength (rad) -- fixed
                       muscle architecture, untouched by scaling/optimization,
                       so it's constant across every sample. Read from
                       ref_cache.per_muscle (already computed once in
                       build_reference_cache.py) rather than reloading the
                       reference model here.

    MaxIsometricForce is NOT extracted here: strength scaling is a fast,
    closed-form calculation applied directly, never fit as a regression --
    see deployment/optimised_model_mtu.py, which calls
    strength/scale_strength_handsfield.py directly instead.
    """
    final_muscles = final_model.getMuscles()

    row: dict[str, float] = {}
    for m in muscle_names:
        fm = final_muscles.get(m)
        ref = ref_cache.per_muscle[m]

        row[f"{m}_Fopt"] = fm.getOptimalFiberLength()
        row[f"{m}_Tsl"] = fm.getTendonSlackLength()
        row[f"{m}_Angle"] = ref.pen_angle_opt

    return row
