function plotFitQuality(residuals, rowNames, variableName, outDir)
% PLOTFITQUALITY  One figure per variable: a box plot per muscle, aligned
% along the x-axis, showing the distribution of that muscle's regression
% residuals (actual - predicted, native units) across every training sample,
% with the individual per-sample residuals scattered on top. This shows
% which muscles fit tightly (narrow box near zero) vs poorly (wide box, or
% systematically offset from zero) at a glance, using the actual per-sample
% error rather than collapsing each muscle down to a single R2/RMSE number
% (R2/RMSE are still in the coefficient CSVs -- this is a complementary,
% more granular diagnostic).
% Saves outDir/<variableName>_fitQuality.png.
%
% residuals: containers.Map from fitLinearSurrogates.m (row name -> per-sample
% residual vector). rowNames: the subset of keys to plot (e.g. every row
% ending in '_Fopt'), in the order they should appear along the x-axis.

muscleNames = erase(rowNames, ['_' variableName]);

xCat = categorical({});
yVals = [];
for i = 1:numel(rowNames)
    r = residuals(rowNames{i});
    xCat = [xCat; repmat(categorical(muscleNames(i)), numel(r), 1)]; %#ok<AGROW>
    yVals = [yVals; r(:)]; %#ok<AGROW>
end
xCat = reordercats(xCat, muscleNames);

fig = figure('Visible', 'off', 'Position', [50 50 max(900, 35*numel(rowNames)) 500]);

boxchart(xCat, yVals, 'BoxFaceColor', [0.6 0.6 0.9], 'MarkerStyle', 'none');
hold on;
swarmchart(xCat, yVals, 10, [0.2 0.2 0.6], 'filled', 'XJitterWidth', 0.6, 'MarkerFaceAlpha', 0.5);
yline(0, 'k--');
hold off;

ylabel(sprintf('%s residual (actual - predicted)', variableName), 'Interpreter', 'none');
title(sprintf('%s per-sample fit error by muscle (n=%d samples/muscle)', variableName, numel(yVals) / numel(rowNames)), 'Interpreter', 'none');
xtickangle(90);
box on;

outPath = fullfile(outDir, sprintf('%s_fitQuality.png', variableName));
exportgraphics(fig, outPath, 'Resolution', 150);
close(fig);
fprintf('Wrote %s\n', outPath);

end
