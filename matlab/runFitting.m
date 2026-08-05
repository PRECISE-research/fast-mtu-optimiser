function runFitting(cfg)
% RUNFITTING  Loads every matlab/runTrainingPipeline.m output row from
% Results/<model>/discreteVariables/*.csv, fits the linear surrogates
% (matlab/fitting/fitLinearSurrogates.m), and writes the deliverable files in
% the same format as ExampleOutputs/:
%   Results/<model>/LinearModels/MTU_muscle_coefficients.csv
%   Results/<model>/LinearModels/pennAngles.csv
% Kept as a separate step from runTrainingPipeline.m so re-fitting (e.g.
% after adding more samples) never requires rerunning the expensive
% simulation pipeline.
%
% No MaxIso_muscle_coefficients.csv: strength scaling is applied directly via
% matlab/strength/scaleStrengthHandsfield.m (called from
% matlab/deployment/optimisedModelMTU.m), not fit as a regression here.

projectRoot = fileparts(fileparts(mfilename('fullpath')));
codeRoot = fullfile(projectRoot, 'matlab'); % includes matlab/vendor/lucas_optimiser via genpath below
addpath(projectRoot);
addpath(genpath(codeRoot));

discreteVarDir = fullfile(cfg.outputDir, 'discreteVariables');
files = dir(fullfile(discreteVarDir, 'sample_*.csv'));
if isempty(files)
    error('runFitting:noData', 'No sample_*.csv files found in %s -- run runTrainingPipeline first.', discreteVarDir);
end

dataTable = table();
for i = 1:numel(files)
    row = readtable(fullfile(files(i).folder, files(i).name));
    dataTable = [dataTable; row]; %#ok<AGROW>
end
fprintf('Loaded %d sample rows from %s.\n', height(dataTable), discreteVarDir);

import org.opensim.modeling.*
refModel = Model(cfg.referenceModelPath);
refModel.initSystem();
muscleNames = getLegMuscleNames(cfg, refModel);

[mtuTable, residuals] = fitLinearSurrogates(cfg, refModel, dataTable, muscleNames);

outDir = fullfile(cfg.outputDir, 'LinearModels');
if ~isfolder(outDir), mkdir(outDir); end

writetable(mtuTable, fullfile(outDir, 'MTU_muscle_coefficients.csv'), 'WriteRowNames', true);

% Pennation angle at optimal fiber length is a fixed architecture property,
% constant across every sample (see extractMuscleParams.m) -- save it once,
% matching the original study's pennAngles.csv convention, rather than as a
% per-muscle fitted variable.
angleCols = dataTable.Properties.VariableNames(endsWith(dataTable.Properties.VariableNames, '_Angle'));
pennAngles = dataTable(1, angleCols);
writetable(pennAngles, fullfile(outDir, 'pennAngles.csv'));

fprintf('Wrote MTU_muscle_coefficients.csv (%d rows), pennAngles.csv\n', height(mtuTable));

foptRowNames = mtuTable.Properties.RowNames(endsWith(mtuTable.Properties.RowNames, '_Fopt'));
tslRowNames = mtuTable.Properties.RowNames(endsWith(mtuTable.Properties.RowNames, '_Tsl'));

foptR2 = mtuTable.R2(endsWith(mtuTable.Properties.RowNames, '_Fopt'));
tslR2 = mtuTable.R2(endsWith(mtuTable.Properties.RowNames, '_Tsl'));
fprintf('Mean R2: Fopt=%.4f, Tsl=%.4f\n', mean(foptR2), mean(tslR2));

[worstFoptR2, worstFoptIdx] = min(foptR2);
fprintf('Worst Fopt fit: %s (R2=%.4f)\n', erase(foptRowNames{worstFoptIdx}, '_Fopt'), worstFoptR2);
[worstTslR2, worstTslIdx] = min(tslR2);
fprintf('Worst Tsl fit: %s (R2=%.4f)\n', erase(tslRowNames{worstTslIdx}, '_Tsl'), worstTslR2);

nQuadFopt = sum(mtuTable.IsQuadratic(endsWith(mtuTable.Properties.RowNames, '_Fopt')));
nQuadTsl = sum(mtuTable.IsQuadratic(endsWith(mtuTable.Properties.RowNames, '_Tsl')));
fprintf('Muscles using quadratic terms (AIC-selected): Fopt=%d/%d, Tsl=%d/%d\n', ...
    nQuadFopt, numel(foptRowNames), nQuadTsl, numel(tslRowNames));
if nQuadFopt > 0
    fprintf('  Fopt quadratic: %s\n', strjoin(erase(foptRowNames(logical(mtuTable.IsQuadratic(endsWith(mtuTable.Properties.RowNames, '_Fopt')))), '_Fopt'), ', '));
end
if nQuadTsl > 0
    fprintf('  Tsl quadratic: %s\n', strjoin(erase(tslRowNames(logical(mtuTable.IsQuadratic(endsWith(mtuTable.Properties.RowNames, '_Tsl')))), '_Tsl'), ', '));
end

plotFitQuality(residuals, foptRowNames, 'Fopt', outDir);
plotFitQuality(residuals, tslRowNames, 'Tsl', outDir);

end
