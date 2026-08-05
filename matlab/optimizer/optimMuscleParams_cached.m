function [scaledModel, SimInfo] = optimMuscleParams_cached(refCache, targModelPath)
% OPTIMMUSCLEPARAMS_CACHED  Drop-in replacement for optim_algorithm\optimMuscleParams_os4.m
% that reuses a refCache built once by buildReferenceCache.m instead of
% recomputing the (identical, every time) reference-model sampling per call.
%
% Per muscle this reproduces the original's linear solve and negative-value
% fallback (lsqnonneg, then the two-stage proportional-tendon fallback)
% exactly -- same A, b, x -- so results should match optimMuscleParams_os4.m
% to numerical precision; see matlab/optimizer/validateOptimizer.m.
%
% Returns the scaled Model (OptimalFiberLength/TendonSlackLength updated
% in-place, matching the original's mutate-and-return behaviour -- caller is
% responsible for model.print(...) if a file is wanted) and a SimInfo struct
% with the same fields as the original (colheader, LmOptLts_ref/opt,
% varPercLmOptLts, sampledEvalPoints, usedEvalPoints, fval -- note
% sampledEvalPoints/usedEvalPoints keep the original's naming even though it
% reads backwards: sampledEvalPoints is actually the *used/OK* count and
% usedEvalPoints is the *total sampled* count).

import org.opensim.modeling.*

scaledModel = Model(targModelPath);
targState = scaledModel.initSystem();
targMuscles = scaledModel.getMuscles();

SimInfo = struct('colheader', {{}}, 'LmOptLts_ref', [], 'LmOptLts_opt', [], ...
    'varPercLmOptLts', [], 'sampledEvalPoints', [], 'usedEvalPoints', [], 'fval', []);

idx = 0;
for g = 1:numel(refCache.groups)
    group = refCache.groups(g);
    MTL_targ_all = sampleGroupedMuscleQuantities(scaledModel, targState, group, refCache.N_eval, 'MTL');

    for m = 1:numel(group.muscleNames)
        muscleName = group.muscleNames{m};
        ref = refCache.perMuscle(muscleName);

        M = MTL_targ_all(muscleName);
        evalTotPoints = size(M,1);
        MTL_targ = M(ref.okList, 1);
        evalOkPoints = numel(MTL_targ);

        A = [ref.LfibNormOnTen_ref, ref.LtenNorm_ref];
        b = MTL_targ;

        x = A\b;
        if min(x) <= 0
            x = lsqnonneg(A,b);
            if min(x) <= 0
                Lten_fraction = ref.Lten_ref ./ ref.MTL_ref;
                Lten_targ = Lten_fraction .* MTL_targ;
                A_1 = ref.LfibNormOnTen_ref;
                b_1 = MTL_targ - Lten_targ;
                x(1) = A_1\b_1;
                b_2 = MTL_targ - A_1*x(1);
                A_2 = ref.LtenNorm_ref;
                x(2) = A_2\b_2;
            end
        end

        fval = norm(A*x - b)^2.0;

        curr_mus_scaled = targMuscles.get(muscleName);
        curr_mus_scaled.setOptimalFiberLength(x(1));
        curr_mus_scaled.setTendonSlackLength(x(2));

        idx = idx + 1;
        SimInfo.colheader{idx} = muscleName;
        SimInfo.LmOptLts_ref(1:2,idx) = ref.LmOptLts;
        SimInfo.LmOptLts_opt(1:2,idx) = x;
        SimInfo.varPercLmOptLts(1:2,idx) = 100*abs(ref.LmOptLts(:) - x(:)) ./ ref.LmOptLts(:);
        SimInfo.sampledEvalPoints(idx) = evalOkPoints;
        SimInfo.usedEvalPoints(idx) = evalTotPoints;
        SimInfo.fval(idx) = fval;
    end
end

end
