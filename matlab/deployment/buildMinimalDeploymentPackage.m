function buildMinimalDeploymentPackage(cfg)
% BUILDMINIMALDEPLOYMENTPACKAGE  (Re)builds minimalDeployment/coefficients/<cfg.modelName>/
% from a fitted model's config + its fitted coefficients, for distribution via
% minimalDeployment/matlab/optimiseModelMTU.m and
% minimalDeployment/python/optimise_model_mtu.py (see minimalDeployment/README.md
% for what that package is and how recipients use it).
%
% Run this AFTER runTrainingPipeline(cfg) and runFitting(cfg) have produced
% Results/<cfg.modelName>/LinearModels/MTU_muscle_coefficients.csv.
%
% Writes (never touches anything outside minimalDeployment/coefficients/<cfg.modelName>/):
%   MTU_muscle_coefficients.csv           <- copied from Results/<model>/LinearModels/
%   handsfieldRegressionCoefficients.csv  <- converted from cfg.handsfieldCoeffFile (xlsx),
%                                             names cleaned the same way
%                                             matlab/strength/scaleStrengthHandsfield.m does,
%                                             so the deployed package never needs an xlsx
%                                             reader (Python's standard library has none).
%   referenceModel.osim                   <- copied from cfg.referenceModelPath
%   config.json                           <- modelName, referenceModelFile, mtuCoefficientsFile,
%                                             handsfieldCoeffFile, contralateralSuffix,
%                                             scaleGroups (name/axis/measureJoint/measureFrame
%                                             only -- "bodies" is a scaleModelManual.m concern,
%                                             not needed for scale-factor RECOVERY), scaleColumnOrder,
%                                             N_eval.
%
% Does NOT verify that cfg.referenceModelPath uses the OpenSim 4.x Frames-based
% .osim schema (<PhysicalOffsetFrame>, <socket_parent_frame>, etc.) that
% minimalDeployment's XML parsing assumes, nor that every cfg.scaleGroups(i)'s
% measureJoint/measureFrame frame is attached directly to its body (no
% intermediate offset-frame chain) -- both hold for RajagopalLaiUhlrich2023 but
% are NOT guaranteed for an arbitrary new model (e.g. the bundled gait2392.osim
% predates the Frames-based schema entirely). See minimalDeployment/README.md,
% "Currently supported models", and check this by hand before trusting the
% packaged output for a genuinely new model.

outDir = fullfile(fileparts(fileparts(fileparts(mfilename('fullpath')))), ... % matlab/deployment/.. -> matlab/.. -> project root
    'minimalDeployment', 'coefficients', cfg.modelName);
if ~isfolder(outDir), mkdir(outDir); end

mtuSrc = fullfile(cfg.outputDir, 'LinearModels', 'MTU_muscle_coefficients.csv');
if ~isfile(mtuSrc)
    error('buildMinimalDeploymentPackage:noCoeffs', ...
        '%s not found -- run runTrainingPipeline(cfg) then runFitting(cfg) first.', mtuSrc);
end
copyfile(mtuSrc, fullfile(outDir, 'MTU_muscle_coefficients.csv'));
fprintf('Copied %s\n', mtuSrc);

hfRaw = readtable(cfg.handsfieldCoeffFile, 'VariableNamingRule', 'preserve');
cleanNames = strtrim(string(hfRaw.MuscleNames));
cleanNames = erase(cleanNames, "'");
cleanNames = erase(cleanNames, '"');
hfOut = table(cleanNames, hfRaw.b1, hfRaw.b2, 'VariableNames', {'MuscleNames','b1','b2'});
writetable(hfOut, fullfile(outDir, 'handsfieldRegressionCoefficients.csv'));
fprintf('Converted %s -> handsfieldRegressionCoefficients.csv (%d rows)\n', cfg.handsfieldCoeffFile, height(hfOut));

copyfile(cfg.referenceModelPath, fullfile(outDir, 'referenceModel.osim'));
fprintf('Copied %s -> referenceModel.osim\n', cfg.referenceModelPath);

scaleGroupsOut = struct('name', {}, 'axis', {}, 'measureJoint', {}, 'measureFrame', {});
for i = 1:numel(cfg.scaleGroups)
    g = cfg.scaleGroups(i);
    scaleGroupsOut(end+1) = struct('name', g.name, 'axis', g.axis, ...
        'measureJoint', g.measureJoint, 'measureFrame', g.measureFrame); %#ok<AGROW>
end

jsonCfg = struct();
jsonCfg.modelName = cfg.modelName;
jsonCfg.referenceModelFile = 'referenceModel.osim';
jsonCfg.mtuCoefficientsFile = 'MTU_muscle_coefficients.csv';
jsonCfg.handsfieldCoeffFile = 'handsfieldRegressionCoefficients.csv';
jsonCfg.contralateralSuffix = cfg.contralateralSuffix;
jsonCfg.scaleGroups = scaleGroupsOut;
jsonCfg.scaleColumnOrder = cfg.scaleColumnOrder;
jsonCfg.N_eval = cfg.N_eval;

fid = fopen(fullfile(outDir, 'config.json'), 'w');
fprintf(fid, '%s', jsonencode(jsonCfg, 'PrettyPrint', true));
fclose(fid);
fprintf('Wrote config.json\n');

fprintf('\nminimalDeployment package for "%s" ready at %s\n', cfg.modelName, outDir);
end
