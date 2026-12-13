# Whole-pipeline timing, with and without Ray

`pipeline_timing.csv` is the per-step time printed by `python run_all.py` (no Ray) and
`python run_all.py --workers 4` (step 3 on 4 Ray workers), one run each, on the NGW server
(NVIDIA GB10, shared with other projects), 13 December 2026. Only step 3 uses Ray; differences
in the other steps are run-to-run variation on a shared machine.
