function groups = groupMusclesByJoints(osimModel, muscleNames, cfg)
% GROUPMUSCLESBYJOINTS  Bucket muscles that share an identical *effective*
% independent-coordinate signature into shared grid-sampling groups.
%
% This replicates -- unchanged -- the DOF resolution logic inside the original
% sampleMuscleQuantities_os4.m (locked coordinates skipped, constrained
% coordinates resolved to their independent coordinate via getIndipCoordAndJoint,
% duplicate independent coordinates collapsed) so that grouping never changes
% which coordinates a muscle is sampled over relative to the original, only
% how many times the grid is regenerated/evaluated. Muscles crossing a locked
% joint therefore group identically to muscles that don't cross it at all,
% matching the original's behaviour exactly.
%
% The one deliberate deviation: if cfg.coordinateRangeOverridesDeg (a
% containers.Map, coordinate name -> [min max] in DEGREES -- degrees because
% that's what a person configuring this actually thinks in; converted to
% radians here, right before use, to match OpenSim's own native units)
% contains an entry for a coordinate, that range is used for grid sampling
% INSTEAD of the model's own <range> -- lets you narrow (e.g. to a realistic
% functional gait ROM instead of the model's full theoretical joint limits)
% or widen the sampled range per coordinate without editing the .osim file.
% Coordinates not present in the map are unaffected (use the model's own
% range, as before). Pass cfg=[] or omit cfg.coordinateRangeOverridesDeg for
% the original, unmodified behaviour.
%
% osimModel must already have had initSystem() called.
%
% Returns a struct array, one entry per group:
%   groups(g).muscleNames   - cell array of muscle names in this group
%   groups(g).DOF_Index     - ordered global coordinate-set indices (as in the
%                             original algorithm) - meaningful ONLY in the model
%                             grouped
%   groups(g).DOF_Names     - the same coordinates by name. Groups built on the
%                             reference model are also sampled on target
%                             models, whose coordinate set can be ordered
%                             differently (a Theia model inserts knee_rot_r
%                             after the knee), so samplers look coordinates up
%                             by name, never by index
%   groups(g).ranges        - Nx2 matrix of [min max] per DOF_Index entry
%   groups(g).increments    - Nx1 vector of per-dof grid increment for N_eval
%                             is NOT baked in here; callers pass N_eval to
%                             sampleGroupedMuscleQuantities separately, which
%                             recomputes increments -- ranges alone are cached.

import org.opensim.modeling.*

if nargin < 3 || isempty(cfg) || ~isfield(cfg, 'coordinateRangeOverridesDeg')
    rangeOverridesDeg = containers.Map('KeyType', 'char', 'ValueType', 'any');
else
    rangeOverridesDeg = cfg.coordinateRangeOverridesDeg;
end

currentState = osimModel.initSystem();

keys = {};
keyDOF = {};
keyRanges = {};
muscleKeyIdx = zeros(numel(muscleNames),1);

for iMus = 1:numel(muscleNames)
    muscleName = muscleNames{iMus};
    muscle = osimModel.getMuscles().get(muscleName);

    muscleCrossedJointSet = getJointsSpannedByMuscle_os4(osimModel, muscle.getName());

    n_dof = 1;
    DOF_Index = [];
    CoordinateBoundaries = {};
    for n_joint = 1:size(muscleCrossedJointSet,2)
        curr_joint = muscleCrossedJointSet{n_joint};
        nDOF = osimModel.getJointSet().get(curr_joint).numCoordinates();
        if nDOF == 0
            continue;
        end

        for n_coord = 0:nDOF-1
            curr_coord = osimModel.getJointSet().get(curr_joint).get_coordinates(n_coord);
            curr_coord_name = char(curr_coord.getName());

            if curr_coord.getLocked(currentState)
                continue;
            end

            if curr_coord.isConstrained(currentState) && ~curr_coord.getLocked(currentState)
                constraint_coord_name = curr_coord_name;
                [ind_coord_name, ~] = getIndipCoordAndJoint(osimModel, constraint_coord_name);
                curr_coord_name = ind_coord_name;
                if sum(ismember(DOF_Index, osimModel.getCoordinateSet.getIndex(curr_coord_name))) > 0
                    continue
                end
                if osimModel.getCoordinateSet.get(curr_coord_name).getLocked(currentState)
                    continue;
                end
            end

            DOF_Index(n_dof) = osimModel.getCoordinateSet.getIndex(curr_coord_name); %#ok<AGROW>
            curr_coord = osimModel.getCoordinateSet.get(DOF_Index(n_dof));

            if isKey(rangeOverridesDeg, curr_coord_name)
                jointRange = deg2rad(rangeOverridesDeg(curr_coord_name));
            else
                jointRange = [curr_coord.getRangeMin(), curr_coord.getRangeMax()];
            end
            CoordinateBoundaries(n_dof) = {jointRange}; %#ok<AGROW>

            n_dof = n_dof + 1;
        end
    end

    if isempty(DOF_Index)
        error('groupMusclesByJoints:noDof', 'Muscle %s has no effective (unlocked) coordinates -- cannot sample.', muscleName);
    end

    key = mat2str(DOF_Index);
    matchIdx = find(strcmp(keys, key), 1);
    if isempty(matchIdx)
        keys{end+1} = key; %#ok<AGROW>
        keyDOF{end+1} = DOF_Index; %#ok<AGROW>
        keyRanges{end+1} = cell2mat(CoordinateBoundaries'); %#ok<AGROW>
        matchIdx = numel(keys);
    end
    muscleKeyIdx(iMus) = matchIdx;
end

groups = struct('muscleNames', {}, 'DOF_Index', {}, 'DOF_Names', {}, 'ranges', {});
for g = 1:numel(keys)
    groups(g).muscleNames = muscleNames(muscleKeyIdx == g); %#ok<AGROW>
    groups(g).DOF_Index = keyDOF{g};
    names = cell(1, numel(keyDOF{g}));
    for d = 1:numel(keyDOF{g})
        names{d} = char(osimModel.getCoordinateSet.get(keyDOF{g}(d)).getName());
    end
    groups(g).DOF_Names = names;
    groups(g).ranges = keyRanges{g};
end

end
