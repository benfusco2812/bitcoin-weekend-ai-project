# Project rules

This project uses two primary references:

- `plan.md` — the approved analysis plan, research question, method, and decision log.
- `data/README.md` — the dataset source, column definitions, units, and the distinction between the full dataset and the analysis window.

Read both before running or changing an analysis.

1. Never modify files in `data/raw/`. Treat raw data as immutable.
2. After every filter, table join/merge, or removal of observations, report the number of rows before and after and the reason for the operation.
3. Every number reported in the analysis must come from a file in `results/`; identify both the generating script and the output file.
4. Follow `plan.md`. Ask before changing the analysis plan, and document every analytical choice.
5. Fix random seeds where applicable. For every model call, record the prompt, the response, the model name, and the model version.
6. Do not make causal claims without a design that supports them. State uncertainties explicitly.
7. Report group means in percent (%) and their difference in percentage points (pp). Do not describe the difference as a percent change.
8. Keep interpretations descriptive. Do not imply causality or statistical significance unless the approved plan specifies an appropriate test.
