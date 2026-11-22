function [mtuTable, residuals] = fitLinearSurrogates(cfg, refModel, dataTable, muscleNames)
% FITLINEARSUROGATES  Generalizes fitLM_DiscreteVariables.m from its two
% hardcoded DOF3_muscles/DOF4_muscles lists (hip-spanning muscles only) to any
% muscle set: relevant predictors are derived per muscle from the model itself
% via getRelevantScaleColumns.m (getJointsSpannedByMuscle_os4 + cfg.jointColumnMap),
% so it applies unchanged to knee/ankle/foot-spanning muscles too.
%
% Fits OptimalFiberLength (Fopt) and TendonSlackLength (Tsl) only -- strength
% (MaxIsometricForce) is no longer fit as a regression here: Handsfield
% strength scaling is a fast, closed-form calculation and never needed a
% surrogate, so matlab/deployment/optimisedModelMTU.m calls
% matlab/strength/scaleStrengthHandsfield.m directly instead.
%
% Per muscle/output, fits BOTH a purely linear model and a linear+quadratic
% model (squared term added for every relevant predictor) and picks whichever
% has the lower AIC by more than AIC_IMPROVEMENT_THRESHOLD -- i.e. quadratic
% terms are only added when they improve the fit enough to justify the extra
% parameters, not by default. This was added after a real Rajagopal2023 run
% showed uniarticular hip-only muscles' Tsl (iliacus_r, psoas_r, glmax1_r)
% fitting far worse than the rest (R2 0.57-0.77): adding quadratic terms to
% just those muscles recovered R2 0.97-0.98, confirming genuine curvature in
% how their tendon length relates to scale factors, not a bug. The threshold
% (2 AIC points) is the standard "substantial support" convention from
% Burnham & Anderson (2002) -- lower is a stricter bar for adding complexity.
%
% dataTable: one row per sample, must contain every cfg.sampleColumnOrder
% column (pelvis_X..foot_r) plus, per muscle, <name>_Fopt, <name>_Tsl columns
% (see matlab/extraction/extractMuscleParams.m).
%
% Returns mtuTable in the same layout as ExampleOutputs/MTU_muscle_coefficients.csv,
% extended with squared-term columns (suffix _sq, zero for every predictor
% not actually used -- whether because it's irrelevant to that muscle, or
% because that muscle's fit stayed linear) and diagnostic columns:
%   mtuTable  : rows <muscle>_Fopt, <muscle>_Tsl; columns Intercept,
%               <scaleColumnOrder>, <scaleColumnOrder>_sq, IsQuadratic,
%               AIC_linear, AIC_quadratic, RMSE, R2.
%   residuals : containers.Map, same row-name keys as mtuTable (e.g.
%               'glmax1_r_Fopt') -> per-sample residual vector (actual -
%               predicted, native units) from whichever model (linear or
%               quadratic) was actually selected.

AIC_IMPROVEMENT_THRESHOLD = 2; % Burnham & Anderson (2002) "substantial support" cutoff

fullScaleCols = cfg.scaleColumnOrder;
nScale = numel(fullScaleCols);
sqCols = strcat(fullScaleCols, '_sq');

mtuVarNames = ['Intercept', fullScaleCols, sqCols, {'IsQuadratic', 'AIC_linear', 'AIC_quadratic', 'RMSE', 'R2'}];

mtuNames = cell(2*numel(muscleNames), 1);
mtuData = zeros(2*numel(muscleNames), numel(mtuVarNames));
residuals = containers.Map('KeyType', 'char', 'ValueType', 'any');

mtuRow = 0;
for i = 1:numel(muscleNames)
    muscleName = muscleNames{i};
    relCols = getRelevantScaleColumns(cfg, refModel, muscleName);
    [~, relIdx] = ismember(relCols, fullScaleCols);

    X = dataTable{:, fullScaleCols(relIdx)};
    for outSuffix = {'Fopt', 'Tsl'}
        outName = [muscleName, '_', outSuffix{1}];
        Y = dataTable.(outName);
        [lm, isQuad, aicLin, aicQuad] = fitWithModelSelection(X, Y, AIC_IMPROVEMENT_THRESHOLD);
        coeffs = lm.Coefficients.Estimate';

        paddedScale = zeros(1, nScale);
        paddedScaleSq = zeros(1, nScale);
        nRel = numel(relIdx);
        paddedScale(relIdx) = coeffs(2:1+nRel);
        if isQuad
            paddedScaleSq(relIdx) = coeffs(2+nRel:1+2*nRel);
        end

        mtuRow = mtuRow + 1;
        mtuNames{mtuRow} = outName;
        mtuData(mtuRow, :) = [coeffs(1), paddedScale, paddedScaleSq, isQuad, aicLin, aicQuad, lm.RMSE, lm.Rsquared.Ordinary];
        residuals(outName) = lm.Residuals.Raw;
    end
end

mtuTable = array2table(mtuData, 'VariableNames', mtuVarNames, 'RowNames', mtuNames);

end

function [chosenLm, isQuadratic, aicLinear, aicQuadratic] = fitWithModelSelection(X, Y, aicThreshold)
% Fits linear and linear+quadratic (squared term per column of X, no cross
% terms) models and picks quadratic only if its AIC beats linear's by more
% than aicThreshold.
lmLinear = fitlm(X, Y);
lmQuad = fitlm([X, X.^2], Y);

aicLinear = lmLinear.ModelCriterion.AIC;
aicQuadratic = lmQuad.ModelCriterion.AIC;

isQuadratic = (aicLinear - aicQuadratic) > aicThreshold;
if isQuadratic
    chosenLm = lmQuad;
else
    chosenLm = lmLinear;
end
end
