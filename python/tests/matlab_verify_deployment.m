% Cross-check 2 helper (MATLAB side): runs matlab/deployment/optimisedModelMTU.m
% on a private copy of matlab/scaled_test.osim, so its output/diagnostics don't
% collide with the Python side's run on its own private copy. See
% python/tests/verify_deployment_against_matlab.py, which drives this via
% `matlab -batch` and then diffs both sides' changeReport.txt.

% Project root is resolved from this script's location (python/tests/), so it
% works wherever the repo is cloned. Set MTU_PROJECT_ROOT to override.
projectRoot = getenv('MTU_PROJECT_ROOT');
if isempty(projectRoot)
    projectRoot = fileparts(fileparts(fileparts(mfilename('fullpath'))));
end
codeRoot = fullfile(projectRoot, 'matlab');
addpath(projectRoot);
addpath(genpath(codeRoot));

inputPath = fullfile(projectRoot, 'python', 'tests', '_verify_deploy', 'matlab_input.osim');

optimisedModelMTU(inputPath, 'Raja', 1.75, 97.8, true, true, false);

fprintf('MATLAB_VERIFY_DONE\n');
