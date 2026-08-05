"""OpenSim-model-topology helpers shared across the pipeline.

Reimplements (does not copy) the two small algorithms from Modenese et al.'s
"Muscle Parameter Optimization Toolbox for OpenSim" that
matlab/vendor/lucas_optimiser/ carries for MATLAB (getJointsSpannedByMuscle_os4.m,
getIndipCoordAndJoint.m) -- Apache License 2.0, see
matlab/vendor/lucas_optimiser/NOTICE.txt and python/NOTICE.txt. Citation if you
use this pipeline: Modenese L, Ceseracciu E, Reggiani M, Lloyd DG (2015).
Estimation of musculotendon parameters for scaled and subject specific
musculoskeletal models using an optimization technique. Journal of
Biomechanics.
"""
