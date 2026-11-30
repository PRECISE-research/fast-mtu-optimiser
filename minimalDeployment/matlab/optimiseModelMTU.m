function optimiseModelMTU(scaledModelPath, modelType, height, mass, optMTU, scaleStrength, coeffDir)
% OPTIMISEMODELMTU  Standalone version of the parent project's
% matlab/deployment/optimisedModelMTU.m: applies a pre-fitted linear surrogate
% for muscle-parameter (OptimalFiberLength/TendonSlackLength) optimization
% and/or Handsfield strength scaling to an already-scaled OpenSim model.
%
% This copy needs ONLY base MATLAB (readtable, jsondecode, xmlread/xmlwrite --
% no toolboxes) and does NOT use the OpenSim API at all: it reads and edits
% the .osim file directly as XML. That means there is no way to run
% equilibrateMuscles or query muscle geometry dynamically, so unlike the
% full-repo version, THIS script cannot produce diagnostic ROM/fiber-length
% plots -- only the .osim output and a text change report. If you have the
% full repo and OpenSim installed, use matlab/deployment/optimisedModelMTU.m
% instead for that extra capability; this file is for distributing to people
% who only need to apply an already-fitted model and don't want the whole
% pipeline or an OpenSim install.
%
%   optimiseModelMTU(scaledModelPath, modelType, height, mass, optMTU, scaleStrength, coeffDir)
%
%   scaledModelPath - path to a scaled .osim file (produced by any scaling
%                     process -- this project's own, or standard OpenSim
%                     ScaleTool marker-based scaling -- as long as it's a
%                     geometrically-scaled variant of the same generic model
%                     the coefficients were fit on).
%   modelType       - selects coeffDir/<modelType>/ for coefficients/config,
%                     e.g. 'Rajagopal2023'.
%   height, mass    - subject height (m) / mass (kg). Required only if
%                     scaleStrength is true; pass [] otherwise.
%   optMTU          - if true (default), sets OptimalFiberLength/TendonSlackLength.
%   scaleStrength   - if true (default), sets MaxIsometricForce (Handsfield).
%   coeffDir        - folder containing <modelType>/{config.json,
%                     MTU_muscle_coefficients.csv,
%                     handsfieldRegressionCoefficients.csv, referenceModel.osim}.
%                     Defaults to the "coefficients" folder shipped alongside
%                     this file (../coefficients relative to this script).
%
% Output: <input name>[_optN<N_eval>][_strengthAdj].osim written next to the
% input file, plus <output name>_diagnostics/changeReport.txt (before/after
% value and %% change for every muscle/property actually touched, printed to
% the console too). Both legs are processed (regression coefficients were fit
% on the right leg only and mirrored to the left using each side's own
% recovered scale factors, exactly as in the full-repo version).
%
% Scale factors are recovered from scaledModelPath's own joint-offset
% geometry (comparing against referenceModel.osim), the same approach as
% matlab/deployment/inferScaleFactors.m, just reimplemented by walking the
% joint's <socket_parent_frame>/<socket_child_frame> to the matching
% <PhysicalOffsetFrame>'s <translation> instead of calling
% Joint.getParentFrame().findTransformInBaseFrame() -- valid because every
% frame used here is directly attached to its body (verified against
% RajagopalLaiUhlrich2023.osim), so translation-in-parent IS the
% transform-in-base-frame; it would NOT be valid for a frame chained through
% another offset frame. PhysicalOffsetFrame names are only unique WITHIN one
% joint's own <frames> list (the same name, e.g. "femur_r_offset", is reused
% with different offsets by more than one joint in this model) -- frame
% lookups here are deliberately scoped to search only within the joint
% element already found, never the whole document, to avoid picking up the
% wrong one.
%
% Requires MATLAB R2016b+ (jsondecode) with no toolboxes.

if nargin < 7 || isempty(coeffDir)
    coeffDir = fullfile(fileparts(mfilename('fullpath')), '..', 'coefficients');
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
    error('optimiseModelMTU:missingHeightMass', ...
        'height and mass are required when scaleStrength is true (pass scaleStrength=false if not needed).');
end

modelDir = fullfile(coeffDir, modelType);
if ~isfolder(modelDir)
    error('optimiseModelMTU:badModelType', 'No coefficients found for modelType ''%s'' (expected folder %s).', modelType, modelDir);
end
cfg = jsondecode(fileread(fullfile(modelDir, 'config.json')));

suffix = '';
if optMTU
    suffix = [suffix, sprintf('_optN%d', cfg.N_eval)];
end
if scaleStrength
    suffix = [suffix, '_strengthAdj'];
end
if isempty(suffix)
    warning('optimiseModelMTU:noOp', 'optMTU and scaleStrength are both false -- nothing to do, no file written.');
    return;
end

% origDoc: untouched, kept only as the "before" reference for the change
% report. doc: the working copy that gets edited and printed.
origDoc = xmlread(scaledModelPath);
doc = xmlread(scaledModelPath);
refDoc = xmlread(fullfile(modelDir, cfg.referenceModelFile));

scaledJointSet = getFirstByTag(doc, 'JointSet');
refJointSet = getFirstByTag(refDoc, 'JointSet');
scaledForceSet = getFirstByTag(doc, 'ForceSet');
origForceSet = getFirstByTag(origDoc, 'ForceSet');

scaleFactors = struct();
for i = 1:numel(cfg.scaleGroups)
    grp = cfg.scaleGroups(i);
    scaleFactors.(grp.name) = measureGroupScale(scaledJointSet, refJointSet, grp);
    if endsWith(grp.name, cfg.contralateralSuffix.right)
        leftGrp = grp;
        leftGrp.name = strrep(grp.name, cfg.contralateralSuffix.right, cfg.contralateralSuffix.left);
        leftGrp.measureJoint = strrep(grp.measureJoint, cfg.contralateralSuffix.right, cfg.contralateralSuffix.left);
        scaleFactors.(leftGrp.name) = measureGroupScale(scaledJointSet, refJointSet, leftGrp);
    end
end

muscleNamesRight = rightMuscleNamesFromCoeffTable(fullfile(modelDir, cfg.mtuCoefficientsFile));
muscleNamesLeft = strrep(muscleNamesRight, cfg.contralateralSuffix.right, cfg.contralateralSuffix.left);

if optMTU
    coefTable = readtable(fullfile(modelDir, cfg.mtuCoefficientsFile), 'ReadRowNames', true);
    applyPerLegRegression(scaledForceSet, coefTable, muscleNamesRight, cfg, scaleFactors);
end

% Strength scaling needs no fitted surrogate, so it covers every muscle the Handsfield table has
% a row for -- including ones the MTU table leaves out (cfg's excludeMuscles).
strengthMuscleNames = {};
if scaleStrength
    strengthMuscleNames = muscleNamesWithHandsfieldRow(modelDir, cfg, scaledForceSet);
    applyStrengthScaling(modelDir, cfg, scaledForceSet, height, mass, strengthMuscleNames);
end

[folder, baseName, ext] = fileparts(scaledModelPath);
outputPath = fullfile(folder, [baseName, suffix, ext]);
xmlwrite(outputPath, doc);
fprintf('Wrote %s\n', outputPath);

diagDir = fullfile(folder, [baseName, suffix, '_diagnostics']);
if ~isfolder(diagDir), mkdir(diagDir); end

% Each property is reported for the muscles that step touched.
mtuMuscleNames = [muscleNamesRight; muscleNamesLeft];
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
writeChangeReport(diagDir, propsToReport, propMuscles, origForceSet, scaledForceSet);

end

% ======================================================================
% XML DOM helpers (Java org.w3c.dom via MATLAB's xmlread -- base MATLAB)
% ======================================================================

function node = getFirstByTag(root, tagName)
list = root.getElementsByTagName(tagName);
if list.getLength() == 0
    error('optimiseModelMTU:tagNotFound', '<%s> not found in model file.', tagName);
end
node = list.item(0);
end

function node = findElementByNameAttr(rootNode, name)
% Search all DESCENDANTS of rootNode (not the whole document -- callers rely
% on this scoping) for the first element whose "name" attribute equals name.
node = [];
all = rootNode.getElementsByTagName('*');
for i = 0:all.getLength()-1
    item = all.item(i);
    if item.hasAttribute('name') && strcmp(char(item.getAttribute('name')), name)
        node = item;
        return;
    end
end
end

function val = getScalarTag(elementNode, tagName)
list = elementNode.getElementsByTagName(tagName);
if list.getLength() == 0
    error('optimiseModelMTU:missingTag', '<%s> not found under element "%s".', tagName, char(elementNode.getAttribute('name')));
end
val = str2double(char(list.item(0).getTextContent()));
end

function setScalarTag(elementNode, tagName, value)
list = elementNode.getElementsByTagName(tagName);
if list.getLength() == 0
    error('optimiseModelMTU:missingTag', '<%s> not found under element "%s".', tagName, char(elementNode.getAttribute('name')));
end
list.item(0).setTextContent(sprintf('%.17g', value));
end

function p = getJointFrameOffset(jointSetNode, jointName, frameSide)
jointNode = findElementByNameAttr(jointSetNode, jointName);
if isempty(jointNode)
    error('optimiseModelMTU:jointNotFound', 'Joint "%s" not found in model.', jointName);
end
switch frameSide
    case 'parent', socketTag = 'socket_parent_frame';
    case 'child',  socketTag = 'socket_child_frame';
    otherwise
        error('optimiseModelMTU:badFrame', 'measureFrame must be ''parent'' or ''child'', got %s', frameSide);
end
socketList = jointNode.getElementsByTagName(socketTag);
frameName = strtrim(char(socketList.item(0).getTextContent()));
% Scoped to jointNode's own descendants -- PhysicalOffsetFrame names repeat
% across different joints in this model (see file header).
frameNode = findElementByNameAttr(jointNode, frameName);
if isempty(frameNode)
    error('optimiseModelMTU:frameNotFound', 'Frame "%s" not found within joint "%s".', frameName, jointName);
end
transList = frameNode.getElementsByTagName('translation');
p = sscanf(char(transList.item(0).getTextContent()), '%f')';
end

function ratio = measureGroupScale(scaledJointSet, refJointSet, grp)
pS = getJointFrameOffset(scaledJointSet, grp.measureJoint, grp.measureFrame);
pR = getJointFrameOffset(refJointSet, grp.measureJoint, grp.measureFrame);
switch grp.axis
    case 'X', ratio = pS(1) / pR(1);
    case 'Y', ratio = pS(2) / pR(2);
    case 'Z', ratio = pS(3) / pR(3);
    otherwise % 'XYZ', isotropic
        ratio = norm(pS) / norm(pR);
end
end

% ======================================================================
% Regression application (mirrors matlab/deployment/optimisedModelMTU.m)
% ======================================================================

function names = rightMuscleNamesFromCoeffTable(coeffFile)
T = readtable(coeffFile);
rowNames = T.Row;
base = erase(rowNames, {'_Fopt', '_Tsl'});
names = unique(base, 'stable');
end

function applyPerLegRegression(forceSet, coefTable, muscleNamesRight, cfg, scaleFactors)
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

        predRight = evalRegressionRow(row, scaleFactors, cfg, rightSuffix);
        predLeft = evalRegressionRow(row, scaleFactors, cfg, leftSuffix);

        setMuscleProperty(forceSet, rightName, suffix{1}, predRight);
        setMuscleProperty(forceSet, leftName, suffix{1}, predLeft);
    end
end
end

function val = evalRegressionRow(row, scaleFactors, cfg, sideSuffix)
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

function setMuscleProperty(forceSet, muscleName, suffix, value)
mus = findElementByNameAttr(forceSet, muscleName);
if isempty(mus)
    error('optimiseModelMTU:muscleNotFound', 'Muscle "%s" not found in model.', muscleName);
end
switch suffix
    case 'Fopt', setScalarTag(mus, 'optimal_fiber_length', value);
    case 'Tsl',  setScalarTag(mus, 'tendon_slack_length', value);
    case 'MaxIso', setScalarTag(mus, 'max_isometric_force', value);
end
end

function val = getMuscleProperty(forceSet, muscleName, propName)
mus = findElementByNameAttr(forceSet, muscleName);
if isempty(mus)
    error('optimiseModelMTU:muscleNotFound', 'Muscle "%s" not found in model.', muscleName);
end
switch propName
    case 'Fopt', val = getScalarTag(mus, 'optimal_fiber_length');
    case 'Tsl',  val = getScalarTag(mus, 'tendon_slack_length');
    case 'MaxIso', val = getScalarTag(mus, 'max_isometric_force');
end
end

% ======================================================================
% Handsfield strength scaling (mirrors matlab/strength/scaleStrengthHandsfield.m
% and recalculateMuscleVolumes_EM.m; ported to work on the XML DOM instead of
% a live Model, and to take an explicit muscleNames list like the full-repo
% version does)
% ======================================================================

function names = muscleNamesWithHandsfieldRow(modelDir, cfg, forceSet)
% Every muscle in the model that the Handsfield coefficient table has a row
% for, in model order. A muscle with no row (a torso muscle, say) keeps its
% force.
hf = readtable(fullfile(modelDir, cfg.handsfieldCoeffFile), 'VariableNamingRule', 'preserve');
coeffNames = cellstr(strtrim(string(hf.MuscleNames)));
names = {};
all = forceSet.getElementsByTagName('*');
for i = 0:all.getLength()-1
    item = all.item(i);
    if ~item.hasAttribute('name'), continue; end
    name = char(item.getAttribute('name'));
    if ismember(name, coeffNames) && ~ismember(name, names) ...
            && item.getElementsByTagName('max_isometric_force').getLength() > 0
        names{end+1, 1} = name; %#ok<AGROW>
    end
end
end

function applyStrengthScaling(modelDir, cfg, forceSet, height, mass, muscleNames)
hf = readtable(fullfile(modelDir, cfg.handsfieldCoeffFile), 'VariableNamingRule', 'preserve');
coeffNames = strtrim(string(hf.MuscleNames));
b1all = hf.b1;
b2all = hf.b2;

n = numel(muscleNames);
muscleInfo = struct();
for i = 1:n
    name = muscleNames{i};
    muscleInfo(i).muscleNames = name;
    muscleInfo(i).muscleOptFiberLength = getMuscleProperty(forceSet, name, 'Fopt') * 100; % m -> cm, Handsfield convention
    muscleInfo(i).specificTension = 55; % N/cm^2, O'Brien et al. 2010
    muscleInfo(i).muscleForce = getMuscleProperty(forceSet, name, 'MaxIso');
    muscleInfo(i).presentVolume = (muscleInfo(i).muscleForce * muscleInfo(i).muscleOptFiberLength) / muscleInfo(i).specificTension;

    match = find(strcmp(coeffNames, name));
    if isempty(match)
        error('optimiseModelMTU:noHandsfieldCoeff', 'No Handsfield coefficient row found for muscle "%s".', name);
    end
    muscleInfo(i).b1 = b1all(match(1));
    muscleInfo(i).b2 = b2all(match(1));
end

totalVolume = (47 * mass * height) + 1285; % Handsfield 2014, fig 5A; single lower limb
muscleInfo = recalculateMuscleVolumesPortable(muscleInfo, totalVolume);

for i = 1:n
    updatedForce = (muscleInfo(i).specificTension * muscleInfo(i).updatedVolume) / muscleInfo(i).muscleOptFiberLength;
    setMuscleProperty(forceSet, muscleInfo(i).muscleNames, 'MaxIso', updatedForce);
end
end

function mInfo = recalculateMuscleVolumesPortable(mInfo, tV)
% Verbatim port of recalculateMuscleVolumes_EM.m's multi-segment volume
% redistribution -- do not "simplify" this; the exact string-matching
% quirks (e.g. the gemelli/obt_internus special case) are load-bearing for
% muscles whose Handsfield-fitted names don't line up cleanly with the
% model's own per-segment naming.
mnames = {mInfo.muscleNames};
imultiseg = ~cellfun(@isempty, regexp(mnames, '\d')) ...
    | contains(mnames, {'addmag','edl','ehl','per','gemelli'});

for ii = 1:length(mnames)
    if mInfo(ii).b1 ~= 0 && mInfo(ii).b2 ~= 0
        mInfo(ii).updatedVolume = (mInfo(ii).b1 * tV) + mInfo(ii).b2;
        if imultiseg(ii) == 1
            mcheck = regexprep(mnames{ii}, '\d+', '');
            iseg = find(contains(mnames, mcheck(1:end-2)) & contains(cellfun(@(v)v(end), mnames, 'UniformOutput', false), mcheck(end)));
            if length(iseg) == 1
                if contains(mcheck, 'addmag')
                    iseg = find(contains(mnames, 'addmag') & contains(cellfun(@(v)v(end), mnames, 'UniformOutput', false), mcheck(end)));
                elseif contains(mcheck, {'edl','ehl'})
                    iseg = find(contains(mnames, {'edl','ehl'}) & contains(cellfun(@(v)v(end), mnames, 'UniformOutput', false), mcheck(end)));
                elseif contains(mcheck, {'per'})
                    iseg = find(contains(mnames, {'per'}) & contains(cellfun(@(v)v(end), mnames, 'UniformOutput', false), mcheck(end)));
                elseif contains(mcheck, {'gemelli'})
                    iseg = find(contains(mnames, {'gemelli'}) & contains(cellfun(@(v)v(end), mnames, 'UniformOutput', false), mcheck(end)));
                end
            end

            totPresentVol = 0;
            for k = 1:length(iseg)
                totPresentVol = totPresentVol + mInfo(iseg(k)).presentVolume;
            end

            if contains(mcheck, {'gemelli'})
                mInfo(ii).updatedVolume = mInfo(ii).updatedVolume * 1/3;
            elseif contains(mcheck, {'obt_internus'})
                iseg = find(contains(mnames, {'gemelli'}) & contains(cellfun(@(v)v(end), mnames, 'UniformOutput', false), mcheck(end)));
                volume_gemelli = (mInfo(iseg(1)).b1 * tV) + mInfo(iseg(1)).b2;
                mInfo(ii).updatedVolume = (mInfo(ii).updatedVolume + volume_gemelli/3) * 1/3;
            else
                mInfo(ii).updatedVolume = mInfo(ii).updatedVolume * mInfo(ii).presentVolume / totPresentVol;
            end
        end
    else
        mInfo(ii).updatedVolume = mInfo(ii).presentVolume;
    end
end
end

% ======================================================================
% Reporting
% ======================================================================

function writeChangeReport(diagDir, propsToReport, propMuscles, origForceSet, newForceSet)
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
fprintf(fid, 'optimiseModelMTU change report -- %s\n', datestr(now));
fprintf(fid, '%-20s %-8s %10s %14s %14s\n', 'Muscle', 'Prop', 'Change', 'Original', 'Optimised');

for i = 1:numel(muscleNames)
    muscleName = muscleNames{i};
    for p = 1:numel(propsToReport)
        propName = propsToReport{p};
        if ~ismember(muscleName, propMuscles{p}), continue; end
        origVal = getMuscleProperty(origForceSet, muscleName, propName);
        newVal = getMuscleProperty(newForceSet, muscleName, propName);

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
