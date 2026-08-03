Unmodified files from the Muscle Parameter Optimization Toolbox (Modenese L,
Ceseracciu E, Reggiani M, Lloyd DG (2015), J. Biomech.), vendored here so this
project doesn't depend on C:\Users\s5119675\PhD\Data_processing\lucas_optimiser
being present. Apache 2.0 licensed -- see LICENSE.txt / NOTICE.txt.

- getJointsSpannedByMuscle_os4.m, getIndipCoordAndJoint.m
    Reused as-is by code/optimizer/groupMusclesByJoints.m,
    code/config/getLegMuscleNames.m, code/fitting/getRelevantScaleColumns.m.

- optimMuscleParams_os4.m, sampleMuscleQuantities_os4.m
    The original (unmodified) per-muscle optimizer -- kept only as the
    correctness baseline for code/optimizer/validateOptimizer.m. Not used by
    the production pipeline (code/runTrainingPipeline.m uses
    code/optimizer/optimMuscleParams_cached.m instead).
