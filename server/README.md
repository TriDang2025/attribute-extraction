# wf_v5.5 server runs

Do `SETUP.md` first, once. Then run two commands, one after the other, inside `tmux` so you can log out:

```bash
tmux new -s v55
cd ~/attribute-extraction
bash server/run_tests.sh      # S2 + S3: smoke test, repeatability, speed, v5.0 Step 3 on dev50 (about 0.5-1.5 h)
bash server/run_main.sh       # S4 + S5: runs a / b / c on dev50 + dev50b, Step 4 at 300 dialogues (about 1-3 h)
```

- Detach with `Ctrl-b d`. Come back with `tmux attach -t v55`.
- Each script ends with `done` or `failed`. On `failed`, send `step1a/results/wf_v55/logs/` (all of it).
- Running a script again skips the finished parts. It never reruns a model call that already has an answer.
- The times are estimates from the laptop's token counts. The speed check in `run_tests.sh` gives the real P40 speed.

| script | GPUs | what it writes (under `step1a/results/wf_v55/`) |
|---|---|---|
| `run_tests.sh` | 0-7 | `s2/smoke.json`; `s2/rep/` (probe runs and `compare_*.json`); `s2/speed/gpu<i>/probe.json`; `s4/a/dev50/step3` |
| `run_main.sh` | 0-6 | `s4/{a,b,c}/` (Step 3, rename, loop 2, `cost.json`, `calls.csv`); `s5/step4/` |

Send the outputs back with:

```bash
cd ~/attribute-extraction
tar czf wf_v55_out.tgz step1a/results/wf_v55
ls -l wf_v55_out.tgz
```

Notes:
- The scripts start one `llama-server` per GPU, on ports 8080-8087, and stop them at the end. Server logs: `logs/server_gpu<i>.log`.
- A stage stops on purpose if a call loses guided decoding (an answer that is not guided JSON). Send the logs, and don't edit anything.
- Nothing here runs on dev50c.
