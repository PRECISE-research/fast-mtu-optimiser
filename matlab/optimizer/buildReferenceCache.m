function refCache = buildReferenceCache(cfg)
% BUILDREFERENCECACHE  Run the expensive reference-model muscle sampling exactly
% ONCE for the whole batch (instead of once per scaled model, as the original
% runLucasOptimizer/optimMuscleParams_os4 does), since the reference model never
% changes across samples. Reuses groupMusclesByJoints + sampleGroupedMuscleQuantities
% so muscles sharing a joint/DOF signature share one grid pass (see those files'
% headers for why this matters -- equilibrateMuscles equilibrates every muscle
% in the model on every call, so evaluating a shared grid once per group instead
% of once per muscle avoids large amounts of redundant equilibration work).
%
% Reproduces -- unchanged -- the per-muscle post-processing from
% optim_algorithm\optimMuscleParams_os4.m (okList filter, LfibNormOnTen_ref,
% LtenNorm_ref, template LmOptLts/PenAngleOpt, and everything the negative-value
% lsqnonneg fallback branch needs) so optimMuscleParams_cached.m can reproduce
% that function's math exactly, just without recomputing the reference side.
%
% Returns a struct:
%   refCache.groups     - struct array from groupMusclesByJoints (reused as-is
%                          for target-model sampling, since scaling never
%                          changes joint topology/locked status)
%   refCache.perMuscle   - containers.Map muscleName -> struct with fields
%                          okList, LfibNormOnTen_ref, LtenNorm_ref, Lten_ref,
%                          MTL_ref, LmOptLts, PenAngleOpt, nTotalPoints
%   refCache.N_eval      - cfg.N_eval this cache was built with

import org.opensim.modeling.*

refModel = Model(cfg.referenceModelPath);
currentState = refModel.initSystem();

muscles = refModel.getMuscles();
muscleNames = getLegMuscleNames(cfg, refModel);

groups = groupMusclesByJoints(refModel, muscleNames, cfg);

limitPenAngle = acos(0.1);
perMuscle = containers.Map('KeyType','char','ValueType','any');

for g = 1:numel(groups)
    group = groups(g);
    Mus_ref = sampleGroupedMuscleQuantities(refModel, currentState, group, cfg.N_eval, 'all');

    for m = 1:numel(group.muscleNames)
        muscleName = group.muscleNames{m};
        curr_mus = muscles.get(muscleName);

        LmOptLts = [curr_mus.getOptimalFiberLength(), curr_mus.getTendonSlackLength()];
        PenAngleOpt = curr_mus.getPennationAngleAtOptimalFiberLength();

        LfibNorm_min = sin(PenAngleOpt) / sin(limitPenAngle);
        if LfibNorm_min < 0.5
            LfibNorm_min = 0.5;
        end

        M = Mus_ref(muscleName); % [MTL, LfibNorm, Lten, Ffib, PenAngle], one row per grid point
        LfibNorm_ref_all = M(:,2);
        okList = (LfibNorm_ref_all > LfibNorm_min);

        LfibNorm_ref = LfibNorm_ref_all(okList);
        Lten_ref = M(okList,3);
        LtenNorm_ref = Lten_ref / LmOptLts(2);
        MTL_ref = M(okList,1);
        penAngle_ref = M(okList,5);
        LfibNormOnTen_ref = LfibNorm_ref .* cos(penAngle_ref);

        s = struct();
        s.okList = okList;
        s.LfibNormOnTen_ref = LfibNormOnTen_ref;
        s.LtenNorm_ref = LtenNorm_ref;
        s.Lten_ref = Lten_ref;
        s.MTL_ref = MTL_ref;
        s.LmOptLts = LmOptLts;
        s.PenAngleOpt = PenAngleOpt;
        s.nTotalPoints = size(M,1);

        perMuscle(muscleName) = s;
    end
end

refCache = struct();
refCache.groups = groups;
refCache.perMuscle = perMuscle;
refCache.N_eval = cfg.N_eval;

end
