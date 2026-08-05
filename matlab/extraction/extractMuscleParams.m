function T = extractMuscleParams(refCache, finalModel, muscleNames)
% EXTRACTMUSCLEPARAMS  One-row table of per-muscle discrete outputs for a
% single (scaled -> optimized) sample:
%   <muscle>_Fopt   OptimalFiberLength (m, native OpenSim units) from finalModel
%   <muscle>_Tsl    TendonSlackLength (m) from finalModel
%   <muscle>_Angle  PennationAngleAtOptimalFiberLength (rad) -- fixed muscle
%                   architecture, untouched by scaling/optimization, so it's
%                   constant across every sample (matches the original study's
%                   convention of saving it once to pennAngles.csv rather than
%                   treating it as a per-sample fitted variable). Read from
%                   refCache.perMuscle (already computed once in
%                   buildReferenceCache.m) rather than reloading the reference
%                   model here.
% Column naming/units match ExampleOutputs/*.csv.
%
% MaxIsometricForce is NOT extracted here: strength scaling is no longer
% fitted as a regression (Handsfield strength scaling is a fast, closed-form
% calculation already -- it never needed a surrogate). See
% matlab/deployment/optimisedModelMTU.m, which calls
% matlab/strength/scaleStrengthHandsfield.m directly instead.

finalMuscles = finalModel.getMuscles();

names = cell(1, 3*numel(muscleNames));
vals = zeros(1, 3*numel(muscleNames));

for i = 1:numel(muscleNames)
    m = muscleNames{i};
    fm = finalMuscles.get(m);
    ref = refCache.perMuscle(m);

    base = (i-1)*3;
    names{base+1} = [m, '_Fopt'];
    names{base+2} = [m, '_Tsl'];
    names{base+3} = [m, '_Angle'];

    vals(base+1) = fm.getOptimalFiberLength();
    vals(base+2) = fm.getTendonSlackLength();
    vals(base+3) = ref.PenAngleOpt;
end

T = array2table(vals, 'VariableNames', names);

end
