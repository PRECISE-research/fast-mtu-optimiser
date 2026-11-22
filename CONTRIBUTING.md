# Contributing

Bug reports, questions, and pull requests are welcome, particularly ones that
improve documentation, add support for further OpenSim models, or extend the
checks of the Python implementation against the MATLAB one.

By taking part you agree to the [code of conduct](CODE_OF_CONDUCT.md).

1. Create a branch from `main`.
2. Keep the MATLAB (`matlab/`) and Python (`python/`) implementations in step:
   a change to one should be mirrored in the other, or the pull request should
   say why not.
3. Check numerical changes against the existing results, using
   `matlab/optimizer/validateOptimizer.m` for the optimiser and the scripts in
   `python/tests/` for the Python port.
4. Leave `matlab/vendor/lucas_optimiser/` unmodified. It is the reference the
   reimplementation is validated against.
5. Do not commit local absolute paths, participant data, or subject-specific
   models. Add a new model by including its generic, unscaled `.osim` and a
   config file, and record its source and licence in
   [NOTICE](NOTICE).
