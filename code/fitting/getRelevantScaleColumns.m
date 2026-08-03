function cols = getRelevantScaleColumns(cfg, refModel, muscleName)
% GETRELEVANTSCALECOLUMNS  Which of cfg.scaleColumnOrder matter for muscleName's
% linear surrogate = union of cfg.jointColumnMap(joint) over every joint the
% muscle spans (getJointsSpannedByMuscle_os4, unchanged). E.g. glmax1_r spans
% only hip_r -> {pelvis_X,pelvis_Y,pelvis_Z,femur_r}; bflh_r spans hip_r and
% walker_knee_r -> union adds tibia_r. Matches your instruction's semimem
% example (attaches pelvis+tibia, also spans femur) and is verified against
% ExampleOutputs: glmax1 (hip-only) already has a nonzero femur_r coefficient
% there, i.e. relevance = attachment/spanned-body chain, not just the muscle's
% own independent coordinates.

jointNameSet = getJointsSpannedByMuscle_os4(refModel, muscleName);

cols = {};
for j = 1:numel(jointNameSet)
    jointName = jointNameSet{j};
    if isKey(cfg.jointColumnMap, jointName)
        cols = [cols, cfg.jointColumnMap(jointName)]; %#ok<AGROW>
    end
end
cols = unique(cols, 'stable');

% keep in canonical cfg.scaleColumnOrder order rather than discovery order
[~, order] = ismember(cols, cfg.scaleColumnOrder);
cols = cfg.scaleColumnOrder(sort(order));

end
