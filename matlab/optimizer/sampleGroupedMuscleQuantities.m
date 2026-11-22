function results = sampleGroupedMuscleQuantities(osimModel, currentState, group, N_eval, mode)
% SAMPLEGROUPEDMUSCLEQUANTITIES  One grid pass shared by every muscle in `group`.
%
% Replaces the eval()-generated nested-loop grid walk in the original
% sampleMuscleQuantities_os4.m with an ndgrid-based enumeration of the exact
% same points (start:increment:limit per dof, identical construction to the
% original, so grid points match to the bit) -- but instead of regenerating
% this grid once per muscle and reading only that one muscle at each point,
% coordinates are set once per point and *every* muscle in the group is read
% off before moving to the next point.
%
% mode = 'all': for each point, sets activation=1 for every muscle in the
%   group, calls osimModel.equilibrateMuscles(currentState) ONCE (this call
%   equilibrates every muscle in the whole model regardless -- see Model.h:
%   "Update the state of all Muscles so they are in equilibrium" -- so doing
%   it once per group instead of once per muscle is a pure win, verified
%   empirically at ~2.4ms/call on this model), then reads
%   [MTL, LfibNorm, Lten, ActiveFiberForce, PennationAngle] per muscle -- same
%   5 columns as the original 'all' case.
% mode = 'MTL': no equilibration needed (position-level only), reads
%   GeometryPath length per muscle.
%
% osimModel must already have had initSystem() called; currentState is that
% same state, reused (not re-initialized per muscle, unlike the original).
%
% Returns a containers.Map: muscle name -> [nPoints x nCols] double matrix.

import org.opensim.modeling.*

nDof = numel(group.DOF_Index);
dofVals = cell(1,nDof);
for d = 1:nDof
    lo = group.ranges(d,1);
    hi = group.ranges(d,2);
    incr = (hi - lo) / (N_eval - 1);
    dofVals{d} = lo:incr:hi;
end

if nDof == 1
    points = dofVals{1}(:);
else
    gridOut = cell(1,nDof);
    [gridOut{:}] = ndgrid(dofVals{:});
    points = zeros(numel(gridOut{1}), nDof);
    for d = 1:nDof
        points(:,d) = gridOut{d}(:);
    end
end
nPoints = size(points,1);

% By name, never by index: the group was built on the reference model and is
% also sampled on target models, whose coordinate set can be ordered
% differently. Indexing set the wrong coordinates on any model with an extra
% coordinate (a Theia model's knee_rot_r shifts every later one), silently
% returning MTLs from the wrong poses.
if ~isfield(group, 'DOF_Names') || isempty(group.DOF_Names)
    error('sampleGroupedMuscleQuantities:noNames', ...
        'Group has no DOF_Names (built before coordinates were stored by name) - rebuild it with groupMusclesByJoints.');
end
coordObjs = cell(1,nDof);
for d = 1:nDof
    coordObjs{d} = osimModel.getCoordinateSet.get(group.DOF_Names{d});
end

nMus = numel(group.muscleNames);
muscleObjs = cell(1,nMus);
for m = 1:nMus
    muscleObjs{m} = osimModel.getMuscles().get(group.muscleNames{m});
end

switch mode
    case 'all'
        nCols = 5;
    case 'MTL'
        nCols = 1;
    otherwise
        error('sampleGroupedMuscleQuantities:badMode', 'Unknown mode %s', mode);
end

% Accumulate into a plain preallocated cell array during the hot loop --
% containers.Map values are copy-out/copy-in on every access, which would
% mean copying the whole nPoints-by-nCols matrix on every single grid point
% (O(nPoints^2) instead of O(nPoints)). Only wrap the finished result in a
% Map once, after the loop, for a convenient name-keyed return value.
resultsCell = cell(1,nMus);
for m = 1:nMus
    resultsCell{m} = zeros(nPoints, nCols);
end

for pt = 1:nPoints
    for d = 1:nDof
        coordObjs{d}.setValue(currentState, points(pt,d));
    end

    switch mode
        case 'all'
            for m = 1:nMus
                muscleObjs{m}.setActivation(currentState, 1.0);
            end
            osimModel.equilibrateMuscles(currentState);
            for m = 1:nMus
                mus = muscleObjs{m};
                resultsCell{m}(pt,:) = [ ...
                    mus.getGeometryPath().getLength(currentState), ...
                    mus.getNormalizedFiberLength(currentState), ...
                    mus.getTendonLength(currentState), ...
                    mus.getActiveFiberForce(currentState), ...
                    mus.getPennationAngle(currentState) ];
            end
        case 'MTL'
            for m = 1:nMus
                resultsCell{m}(pt,1) = muscleObjs{m}.getGeometryPath().getLength(currentState);
            end
    end
end

results = containers.Map(group.muscleNames, resultsCell);

end
