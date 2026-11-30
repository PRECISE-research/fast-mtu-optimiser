function optimisedModelMTU(scaledModel, modelType, height, mass, optMTU, scaleStrength, plotResults)
% OPTIMISEDMODELMTU  Applies both muscle-parameter processes to an
% already-scaled OpenSim model in one call, and PRINTS the result alongside
% the input model (no return value):
%
%   optMTU        - instant regression-based replacement for the slow
%                    LucasOptimizer: applies the fitted linear surrogate from
%                    matlab/runFitting.m (Results/<model>/LinearModels/MTU_muscle_coefficients.csv)
%                    to set OptimalFiberLength/TendonSlackLength.
%   scaleStrength - Handsfield strength scaling, applied DIRECTLY via
%                    matlab/strength/scaleStrengthHandsfield.m (not a
%                    regression -- Handsfield's volume/force calculation is
%                    already a fast, closed-form formula, so a surrogate
%                    would only add approximation error for no speed
%                    benefit). Needs height/mass since those are genuine
%                    subject-specific inputs to that calculation, not
%                    recoverable from the model's geometry.
%
%   optimisedModelMTU(scaledModel, modelType, height, mass, optMTU, scaleStrength, plotResults)
%
%   scaledModel    - path to a scaled .osim file, OR an already-loaded
%                    org.opensim.modeling.Model that was itself loaded from a
%                    file (its getInputFileName() is used to find "alongside"
%                    -- pass a path if you built the Model some other way).
%   modelType      - 'Raja' or 'gait2392' -- selects which fitted
%                    coefficients/reference model/Handsfield coefficient file
%                    to use (config_Rajagopal2023.m / config_gait2392.m).
%   height, mass   - subject height (m) / mass (kg). Required only if
%                    scaleStrength is true; pass [] when not needed.
%   optMTU         - if true (default), sets OptimalFiberLength/TendonSlackLength.
%   scaleStrength  - if true (default), sets MaxIsometricForce.
%   plotResults    - if true (default false), also plots normalized fiber
%                    length across each of hip_flexion/hip_adduction/
%                    knee_angle/ankle_angle's full range of motion, input vs
%                    optimized model (see PLOTTING below).
%
% Output filename = <input name>[_optN<N_eval>][_strengthAdj].osim, written
% next to the input file -- e.g. "subject01_scaled.osim" with optMTU=true
% (N_eval=12) and scaleStrength=true becomes
% "subject01_scaled_optN12_strengthAdj.osim". N_eval in the suffix is the
% grid resolution the MTU coefficients were TRAINED with (cfg.N_eval), for
% traceability, not anything recomputed here. If both optMTU and
% scaleStrength are false there is nothing to change and no file is written
% (would otherwise collide with the input filename).
%
% scaledModel need not have been produced by this project's own
% scaleModelManual.m -- scale factors are *recovered* from scaledModel's own
% geometry (matlab/deployment/inferScaleFactors.m), so any model scaled from
% the same generic model (standard marker-based ScaleTool scaling included)
% works. MTU coefficients were fit on the right leg only (see
% ProjectInstructions.txt); optMTU applies them to both legs, using each
% side's own recovered scale factors against the right-leg-fit coefficients
% (assumes bilateral symmetry of the muscle-parameter-vs-scale-factor
% relationship, not that the two sides are scaled identically -- verified
% against a model with deliberately asymmetric left/right scale factors, see
% matlab/deployment/inferScaleFactors.m). scaleStrength processes both legs'
% actual muscles directly (no fitted relationship involved, so no
% left/right-symmetry assumption either).
%
% REPORTING: whenever optMTU and/or scaleStrength changes anything, a
% before/after change report (e.g. "glmax1_r Fopt: +20.3% (0.140000 ->
% 0.168420)") is printed to the console AND written to
% <output name>_diagnostics/changeReport.txt, covering every muscle actually
% touched (both legs) and every property actually changed (Fopt/Tsl if
% optMTU, MaxIso if scaleStrength).
%
% PLOTTING (plotResults=true): for each of hip_flexion_r, hip_adduction_r,
% knee_angle_r, ankle_angle_r in turn, every OTHER of those four coordinates
% is reset to 0, then that one coordinate alone is swept across its full
% range of motion (cfg.coordinateRangeOverridesDeg if set, else the
% coordinate's own model-defined range) -- "mobilised separately". At each
% point, normalized fiber length is recorded (activation=1,
% equilibrateMuscles, matching this project's existing sampling convention --
% see matlab/optimizer/sampleGroupedMuscleQuantities.m) for every RIGHT-LEG
% muscle that spans that coordinate (via matlab/optimizer/groupMusclesByJoints.m
% -- same joint/DOF resolution used to build the training grid, so "relevant"
% here means the same thing it does everywhere else in this pipeline; e.g.
% only hip-spanning muscles for the hip_flexion figure), for both the input
% model and the optimized model. One figure per coordinate is saved to
% <output name>_diagnostics/ROM_<coordinate>.png, one subplot per muscle,
% black = input model, red = optimized model. Plotting is right-leg only
% (this pipeline's coefficients are fit/scoped to the right leg throughout --
% see ProjectInstructions.txt); the change report above still covers both
% legs.

if nargin < 7 || isempty(plotResults)
    plotResults = false;
end
if nargin < 6 || isempty(scaleStrength)
    scaleStrength = true;
end
if nargin < 5 || isempty(optMTU)
    optMTU = true;
end
if nargin < 4
    mass = [];
end
if nargin < 3
    height = [];
end
if scaleStrength && (isempty(height) || isempty(mass))
    error('optimisedModelMTU:missingHeightMass', ...
        'height and mass are required when scaleStrength is true (pass scaleStrength=false if not needed).');
end

switch modelType
    case 'Raja'
        cfg = config_Rajagopal2023();
    case 'gait2392'
        cfg = config_gait2392();
    otherwise
        error('optimisedModelMTU:badModelType', 'modelType must be ''Raja'' or ''gait2392'', got ''%s''.', modelType);
end

import org.opensim.modeling.*
if ischar(scaledModel) || isstring(scaledModel)
    inputPath = char(scaledModel);
    model = Model(inputPath);
else
    model = scaledModel;
    inputPath = char(model.getInputFileName());
    if isempty(inputPath)
        error('optimisedModelMTU:noInputPath', ...
            'Cannot determine where to print the output: the given Model was not loaded from a file. Pass a file path instead.');
    end
end
model.initSystem();

suffix = '';
if optMTU
    suffix = [suffix, sprintf('_optN%d', cfg.N_eval)];
end
if scaleStrength
    suffix = [suffix, '_strengthAdj'];
end
if isempty(suffix)
    warning('optimisedModelMTU:noOp', 'optMTU and scaleStrength are both false -- nothing to do, no file written.');
    return;
end

% Loaded fresh (not model.clone()) so it's unambiguously the untouched input,
% used as the "before" reference for both the change report and the plots.
originalModel = Model(inputPath);
originalModel.initSystem();

refModel = Model(cfg.referenceModelPath);
refModel.initSystem();

muscleNamesRight = getLegMuscleNames(cfg, refModel);
muscleNamesLeft = strrep(muscleNamesRight, cfg.contralateralSuffix.right, cfg.contralateralSuffix.left);

if optMTU
    scaleFactors = inferScaleFactors(model, refModel, cfg);
    mtuFile = fullfile(cfg.outputDir, 'LinearModels', 'MTU_muscle_coefficients.csv');
    mtuTable = readCoeffTable(mtuFile);
    applyPerLegRegression(model, mtuTable, muscleNamesRight, cfg, scaleFactors);
end

% Strength scaling needs no fitted surrogate, so it covers every muscle the
% Handsfield table has a row for -- including ones cfg.excludeMuscles keeps
% out of the optimiser.
strengthMuscleNames = {};
if scaleStrength
    strengthMuscleNames = muscleNamesWithHandsfieldRow(cfg, model);
    scaleStrengthHandsfield(cfg, model, height, mass, strengthMuscleNames);
end

[folder, baseName, ext] = fileparts(inputPath);
outputPath = fullfile(folder, [baseName, suffix, ext]);
model.print(outputPath);
fprintf('Wrote %s\n', outputPath);

diagDir = fullfile(folder, [baseName, suffix, '_diagnostics']);
if ~isfolder(diagDir), mkdir(diagDir); end

% Each property is reported for the muscles that step touched.
mtuMuscleNames = [muscleNamesRight, muscleNamesLeft];
propsToReport = {};
propMuscles = {};
if optMTU
    propsToReport = [propsToReport, {'Fopt', 'Tsl'}];
    propMuscles = [propMuscles, {mtuMuscleNames, mtuMuscleNames}];
end
if scaleStrength
    propsToReport = [propsToReport, {'MaxIso'}];
    propMuscles = [propMuscles, {strengthMuscleNames}];
end
writeChangeReport(diagDir, propsToReport, propMuscles, originalModel, model);

if plotResults
    plotROMFiberLengths(diagDir, model, originalModel, muscleNamesRight, cfg);
end

end

function T = readCoeffTable(filePath)
if ~isfile(filePath)
    error('optimisedModelMTU:noCoeffFile', ...
        'Fitted coefficient file not found: %s -- run matlab/runTrainingPipeline.m then matlab/runFitting.m first.', filePath);
end
T = readtable(filePath, 'ReadRowNames', true);
end

function applyPerLegRegression(model, coefTable, muscleNamesRight, cfg, scaleFactors)
muscles = model.getMuscles();
rightSuffix = cfg.contralateralSuffix.right;
leftSuffix = cfg.contralateralSuffix.left;

for i = 1:numel(muscleNamesRight)
    rightName = muscleNamesRight{i};
    leftName = strrep(rightName, rightSuffix, leftSuffix);

    for suffix = {'Fopt', 'Tsl'}
        rowName = [rightName, '_', suffix{1}];
        if ~ismember(rowName, coefTable.Properties.RowNames)
            continue;
        end
        row = coefTable(rowName, :);

        predRight = evalRow(row, scaleFactors, cfg, rightSuffix);
        predLeft = evalRow(row, scaleFactors, cfg, leftSuffix);

        setMuscleProperty(muscles, rightName, suffix{1}, predRight);
        setMuscleProperty(muscles, leftName, suffix{1}, predLeft);
    end
end
end

function val = evalRow(row, scaleFactors, cfg, sideSuffix)
% Squared-term columns (fitLinearSurrogates.m's IsQuadratic model selection)
% are always summed in too, unconditionally -- they're exactly zero for
% every predictor that wasn't part of the chosen model (irrelevant to this
% muscle, or that muscle's fit stayed linear), so adding them is a no-op in
% those cases rather than something that needs branching on IsQuadratic here.
val = row.Intercept;
for c = 1:numel(cfg.scaleColumnOrder)
    colName = cfg.scaleColumnOrder{c};
    if startsWith(colName, 'pelvis')
        sfFieldName = colName; % pelvis is unpaired, shared by both legs
    else
        sfFieldName = [colName(1:end-length(cfg.contralateralSuffix.right)), sideSuffix];
    end
    sf = scaleFactors.(sfFieldName);
    val = val + row.(colName) * sf;
    sqColName = [colName '_sq'];
    if ismember(sqColName, row.Properties.VariableNames)
        val = val + row.(sqColName) * sf^2;
    end
end
end

function setMuscleProperty(muscles, muscleName, suffix, value)
mus = muscles.get(muscleName);
switch suffix
    case 'Fopt'
        mus.setOptimalFiberLength(value);
    case 'Tsl'
        mus.setTendonSlackLength(value);
end
end

function val = getMuscleProperty(model, muscleName, propName)
mus = model.getMuscles().get(muscleName);
switch propName
    case 'Fopt'
        val = mus.getOptimalFiberLength();
    case 'Tsl'
        val = mus.getTendonSlackLength();
    case 'MaxIso'
        val = mus.getMaxIsometricForce();
end
end

function writeChangeReport(diagDir, propsToReport, propMuscles, originalModel, newModel)
% propMuscles{p}: the muscles propsToReport{p} is reported for.
muscleNames = {};
for p = 1:numel(propMuscles)
    for i = 1:numel(propMuscles{p})
        if ~ismember(propMuscles{p}{i}, muscleNames)
            muscleNames{end+1} = propMuscles{p}{i}; %#ok<AGROW>
        end
    end
end
reportPath = fullfile(diagDir, 'changeReport.txt');
fid = fopen(reportPath, 'w');
fprintf(fid, 'optimisedModelMTU change report -- %s\n', datestr(now));
fprintf(fid, '%-20s %-8s %10s %14s %14s\n', 'Muscle', 'Prop', 'Change', 'Original', 'Optimised');

for i = 1:numel(muscleNames)
    muscleName = muscleNames{i};
    for p = 1:numel(propsToReport)
        propName = propsToReport{p};
        if ~ismember(muscleName, propMuscles{p}), continue; end
        origVal = getMuscleProperty(originalModel, muscleName, propName);
        newVal = getMuscleProperty(newModel, muscleName, propName);

        if abs(origVal) > eps
            pctStr = sprintf('%+.1f%%', 100 * (newVal - origVal) / origVal);
        else
            pctStr = 'N/A (orig=0)';
        end

        line = sprintf('%-20s %-8s %10s %14.6g %14.6g\n', muscleName, propName, pctStr, origVal, newVal);
        fprintf('%s', line);
        fprintf(fid, '%s', line);
    end
end

fclose(fid);
fprintf('Wrote %s\n', reportPath);
end

function plotROMFiberLengths(diagDir, optModel, origModel, muscleNamesRight, cfg)
% See PLOTTING in the header comment. Right-leg only.
N_ROM_POINTS = 30;
baseCoordNames = {'hip_flexion', 'hip_adduction', 'knee_angle', 'ankle_angle'};
coordNames = strcat(baseCoordNames, cfg.contralateralSuffix.right);

import org.opensim.modeling.*
coordSet = optModel.getCoordinateSet();
existing = false(size(coordNames));
for c = 1:numel(coordNames)
    existing(c) = coordSet.getIndex(coordNames{c}) >= 0;
end
if ~all(existing)
    warning('optimisedModelMTU:missingCoordinate', ...
        'Coordinate(s) not found in model, skipping: %s', strjoin(coordNames(~existing), ', '));
    coordNames = coordNames(existing);
end
if isempty(coordNames)
    return;
end

coordToMuscles = mapCoordinatesToMuscles(optModel, muscleNamesRight, cfg, coordNames);

optState = optModel.initSystem();
origState = origModel.initSystem();

for c = 1:numel(coordNames)
    coordName = coordNames{c};
    relevantMuscles = coordToMuscles(coordName);
    if isempty(relevantMuscles)
        continue;
    end

    rangeRad = getCoordRangeRad(optModel, coordName, cfg);
    anglesRad = linspace(rangeRad(1), rangeRad(2), N_ROM_POINTS);

    normFL_opt = sampleNormFiberLengthSweep(optModel, optState, coordNames, coordName, anglesRad, relevantMuscles);
    normFL_orig = sampleNormFiberLengthSweep(origModel, origState, coordNames, coordName, anglesRad, relevantMuscles);

    outPath = fullfile(diagDir, sprintf('ROM_%s.png', coordName));
    saveROMFigure(coordName, rad2deg(anglesRad), relevantMuscles, normFL_orig, normFL_opt, outPath);
end
end

function coordToMuscles = mapCoordinatesToMuscles(model, muscleNamesRight, cfg, coordNames)
% Reuses groupMusclesByJoints.m's exact joint/DOF resolution (locked/
% constrained-coordinate handling included) so "relevant muscle for
% coordinate C" means the same thing here as it does for the training grid.
groups = groupMusclesByJoints(model, muscleNamesRight, cfg);
coordSet = model.getCoordinateSet();

coordToMuscles = containers.Map(coordNames, repmat({{}}, 1, numel(coordNames)));
for g = 1:numel(groups)
    for d = 1:numel(groups(g).DOF_Index)
        cName = char(coordSet.get(groups(g).DOF_Index(d)).getName());
        if isKey(coordToMuscles, cName)
            coordToMuscles(cName) = union(coordToMuscles(cName), groups(g).muscleNames);
        end
    end
end
end

function rangeRad = getCoordRangeRad(model, coordName, cfg)
if isfield(cfg, 'coordinateRangeOverridesDeg') && isKey(cfg.coordinateRangeOverridesDeg, coordName)
    rangeRad = deg2rad(cfg.coordinateRangeOverridesDeg(coordName));
else
    coord = model.getCoordinateSet().get(coordName);
    rangeRad = [coord.getRangeMin(), coord.getRangeMax()];
end
end

function normFL = sampleNormFiberLengthSweep(model, state, allCoordNames, activeCoordName, anglesRad, muscleNames)
% All four candidate coordinates reset to 0 first ("mobilised separately"),
% then only activeCoordName is swept across anglesRad.
coordSet = model.getCoordinateSet();
for c = 1:numel(allCoordNames)
    coordSet.get(allCoordNames{c}).setValue(state, 0);
end
activeCoord = coordSet.get(activeCoordName);

muscles = model.getMuscles();
muscleObjs = cell(1, numel(muscleNames));
for m = 1:numel(muscleNames)
    muscleObjs{m} = muscles.get(muscleNames{m});
end

normFL = zeros(numel(anglesRad), numel(muscleNames));
for pt = 1:numel(anglesRad)
    activeCoord.setValue(state, anglesRad(pt));
    for m = 1:numel(muscleObjs)
        muscleObjs{m}.setActivation(state, 1.0);
    end
    model.equilibrateMuscles(state);
    for m = 1:numel(muscleObjs)
        normFL(pt, m) = muscleObjs{m}.getNormalizedFiberLength(state);
    end
end
end

function saveROMFigure(coordName, angles_deg, muscleNames, normFL_orig, normFL_opt, outPath)
nMus = numel(muscleNames);
nCols = ceil(sqrt(nMus));
nRows = ceil(nMus / nCols);

fig = figure('Visible', 'off', 'Position', [50 50 max(300, 280*nCols) max(250, 220*nRows)]);
tl = tiledlayout(fig, nRows, nCols, 'Padding', 'compact', 'TileSpacing', 'compact');
title(tl, sprintf('Normalized fiber length vs %s', coordName), 'Interpreter', 'none');

for m = 1:nMus
    ax = nexttile(tl);
    hOrig = plot(ax, angles_deg, normFL_orig(:, m), 'k-', 'LineWidth', 1.2);
    hold(ax, 'on');
    hOpt = plot(ax, angles_deg, normFL_opt(:, m), 'r-', 'LineWidth', 1.2);
    hold(ax, 'off');
    title(ax, muscleNames{m}, 'Interpreter', 'none');
    xlabel(ax, [coordName, ' (deg)'], 'Interpreter', 'none');
    ylabel(ax, 'norm fiber length');
    box(ax, 'on');
    if m == 1
        lgd = legend(ax, [hOrig, hOpt], {'Input model', 'Optimised model'}, 'Location', 'best');
        lgd.Interpreter = 'none';
    end
end

exportgraphics(fig, outPath, 'Resolution', 150);
close(fig);
fprintf('Wrote %s\n', outPath);
end
