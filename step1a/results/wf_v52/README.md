# wf_v5.2 (diary Nov 28, CPU only)

Base: branch wf-v5.1 at 83e7d32a. Plan + resume markers: OneDrive `report/3_main/wf_v5.2/wf_v5.2_plan.md`.

- `s0_check.txt`: S0.2, the C3 scorer reproduces the v5.1 C3 summary (written by `scripts/d1_wrong_v52.py`).
- `d1/`: D1 new wrong columns (`scripts/d1_wrong_v52.py`; `tags.csv` and `d1_summary.md` by hand).
- `d2/`: D2 R3 counterfactual, replay estimate (`scripts/d2_r3_replay_v52.py`).
- `d3/`: D3 blind human-check sheets `human_check_<set>.csv` (fill `real`, `same_as`), key `human_check_key_<set>.csv`, list `cols_<set>.csv` (`scripts/d3_sheet_v52.py`).
- `d4/`: D4 TEAR scoring with today's rules + overlap (`scripts/d4_tear_v52.py`; `--tear <set>=<file>` for a real run); notes `tear_inputs.md`, `tear_gpu_estimate.md`, `d4_summary.md`.
