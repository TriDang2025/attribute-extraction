# wf_v5.4 (diary Nov 30)

Base: branch wf-v5.3 at 2b23d4ac. CPU tasks F1-F4; F0 (GPU) needs the user's Colab sign-in. Report: OneDrive `report/3_main/wf_v5.4/wf_v5.4_report.md`.
- `f1/`: F1 v5.1 with the human check (`scripts/f1_human_v54.py`; filled sheets `human_check_<set>.csv`, copies of the Overleaf files).
- `f2/`: F2 number of entity groups k = 3-8, silhouette + eigengap, look only (`scripts/f2_k_entities_v54.py`; segment cache in `f2/work/`, not for git).
- `f3/`: F3 Step 4 pass 1 in batches, switch `p1_batch` (`s1a/step4_p1batch_v54.py`, test `scripts/f3_p1batch_v54.py`; F3b switch `pair_cols`, `s1a/step4_paircap_v54.py`; `f3/work/` not for git).
- `f4/`: F4 cost of one real run (`scripts/f4_cost_v54.py`, reuses `scripts/e3_cost_v53.py`; figure in OneDrive report/3_main/wf_v5.4/).
