function muscleNames = getLegMuscleNames(cfg, osimModel)
% GETLEGMUSCLENAMES  Muscles this pipeline should process: name ends in
% cfg.muscleSuffix (e.g. '_r') AND spans at least one joint in
% cfg.jointColumnMap, MINUS anything listed in cfg.excludeMuscles. The joint
% check matters for models that have torso muscles sharing the same
% right/left naming convention as leg muscles -- e.g. gait2392's
% ercspn_r/intobl_r/extobl_r end in '_r' but only cross the "back" joint, not
% any leg joint, so a name-suffix filter alone would wrongly include them
% (and then getRelevantScaleColumns.m would find zero relevant scale columns
% for them, breaking fitlm). This model's own leg muscles all pass the joint
% check trivially -- Rajagopal2023 doesn't have any torso muscles ending in
% '_r' to begin with -- but the check is here so the same code works
% unmodified on a model that does.
%
% cfg.excludeMuscles (cell array of right-leg muscle names, e.g. {'edl_r'})
% is optional -- omit it, or leave it {}, to process every leg muscle.
% Because this is the single function everything else calls to get the
% muscle list (buildReferenceCache.m, scaleStrengthHandsfield.m callers,
% runTrainingPipeline.m, runFitting.m, optimisedModelMTU.m), an exclusion
% here is honoured consistently everywhere: training data is never generated
% for that muscle, no coefficient row is fit for it, and optimisedModelMTU
% leaves it untouched on both legs.

import org.opensim.modeling.*

muscles = osimModel.getMuscles();
legJoints = keys(cfg.jointColumnMap);

if isfield(cfg, 'excludeMuscles')
    excluded = cfg.excludeMuscles;
else
    excluded = {};
end

muscleNames = {};
for i = 0:muscles.getSize()-1
    name = char(muscles.get(i).getName());
    if ~endsWith(name, cfg.muscleSuffix)
        continue;
    end
    if ismember(name, excluded)
        continue;
    end
    jointsSpanned = getJointsSpannedByMuscle_os4(osimModel, name);
    if any(ismember(jointsSpanned, legJoints))
        muscleNames{end+1} = name; %#ok<AGROW>
    end
end

end
