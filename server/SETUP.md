# wf_v5.5 server setup (type by hand, once)

Lab server, 8 x Tesla P40. About 1 h, mostly downloads and the llama.cpp build. Each step says what you should see.
At the end, send back the lines marked **SEND**.

## 1. Check the machine

```bash
nvidia-smi
nvcc --version
lscpu | grep -E "Model name|^CPU\(s\)"
free -g
df -h ~
python3 --version
cmake --version
```

You should see 8 GPUs "Tesla P40" with about 24 GB each and nothing running on them.
- **SEND:** the driver version and CUDA version (top line of `nvidia-smi`), the `nvcc` release, the CPU model, the RAM, the free disk space, and the Python and cmake versions.
- You need about 15 GB of free disk space.
- No `nvcc`: install the CUDA toolkit (12.x supports the P40) before step 3.
- cmake older than 3.18: `pip install --user cmake==3.31.6`.

## 2. Get the code and the data

```bash
cd ~
git clone https://github.com/TriDang2025/attribute-extraction.git
cd attribute-extraction
git checkout wf-v5.5
```

Copy `v55_data.tgz` (sent separately, about 120 MB) into `~/attribute-extraction`, then:

```bash
tar xzf v55_data.tgz
ls server/tokenizer_llama31 chunking/data
```

You should see `tokenizer.json` and `MULTIWOZ2.4.zip` among the files.

## 3. Build llama.cpp (pinned: tag b11139, commit 42916d83) for the P40

```bash
cd ~
git clone https://github.com/ggml-org/llama.cpp.git
cd llama.cpp
git checkout b11139
git rev-parse --short=8 HEAD
cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=61 -DCMAKE_BUILD_TYPE=Release
cmake --build build -j 16 --target llama-server
ls -l build/bin/llama-server
```

- `git rev-parse` must print `42916d83`.
- The build takes about 10-20 min.
- The last line must list the file `build/bin/llama-server`.

## 4. Download the model and check its hash

This is Llama-3.1-8B-Instruct Q8_0, 8,540,775,776 bytes.

```bash
mkdir -p ~/models && cd ~/models
wget -c https://huggingface.co/lmstudio-community/Meta-Llama-3.1-8B-Instruct-GGUF/resolve/main/Meta-Llama-3.1-8B-Instruct-Q8_0.gguf
sha256sum Meta-Llama-3.1-8B-Instruct-Q8_0.gguf
```

The hash must be `332bcabfdcdb2c2e957b1c3dda6fe7832a814450df1f1393e0f50fd2fe5e3d90`. If it differs, delete the file and download again.

## 5. Python environment

The runner needs Python 3.12.

```bash
python3.12 -m venv ~/venvs/v55
~/venvs/v55/bin/pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu
~/venvs/v55/bin/pip install -r ~/attribute-extraction/server/requirements.txt
~/venvs/v55/bin/pip install --no-deps "chunking_evaluation @ git+https://github.com/brandonstarxel/chunking_evaluation@e708410d1c61cb76a85cd9d433630ef89b9c6b85"
~/venvs/v55/bin/python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-m3', revision='5617a9f61b028005a4858fdac845db406aefb181'); print('bge-m3 ok')"
~/venvs/v55/bin/python -c "from chunking_evaluation.chunking import ClusterSemanticChunker; import gliner, hdbscan, umap; print('step1a imports ok', gliner.__version__)"
```
- `requirements.txt` has GLiNER and the Step 1a-2 packages (Chroma chunker, hdbscan, umap) since wf_v5.7: loop 2 (evidence check) and dev50c Step 1a-2 need them.
- No `python3.12`: use `uv venv --python 3.12 ~/venvs/v55`, then `uv pip install --python ~/venvs/v55/bin/python ...` with the same arguments.
- The last command downloads bge-m3 (about 2.3 GB) and must print `bge-m3 ok`.

## 6. Settings

Open `~/attribute-extraction/server/env.sh` and check the paths in `PY`, `LLAMA_SERVER` and `GGUF`. The defaults match the steps above.

## 7. Test: one server, one request, then the fake run

```bash
cd ~/attribute-extraction
source server/env.sh
CUDA_VISIBLE_DEVICES=0 $LLAMA_SERVER -m $GGUF --host 127.0.0.1 --port 8080 -c 32768 -np 1 -ngl 99 > /tmp/srv0.log 2>&1 &
sleep 60
curl -s http://127.0.0.1:8080/v1/models
cd step1a
$PY scripts/gpu_v55.py smoke --endpoints http://127.0.0.1:8080 --gguf $GGUF --gguf-sha $GGUF_SHA --out /tmp/v55smoke
$PY scripts/gpu_v55.py step3 --run a --sets dev50 --fake --root /tmp/v55fake
kill %1
```

- `curl` prints a JSON with the model name. If it prints nothing, wait 30 s and try again, then look at `/tmp/srv0.log`.
- The smoke test prints `"stop"`, `{"a": "x"}` (or `"y"`) and `true`.
- The fake run ends with a line `step3 dev50: ... calls | columns ...` and takes about 1-3 min. It checks the Python packages without the GPU.
- **SEND:** the output of the smoke test and of `grep -iE "CUDA|compute capability|VRAM|offloaded" /tmp/srv0.log | head`.

## 8. GLiNER (wf_v5.7: loop 2 and dev50c Step 1a-2)

Copy `v56_data.tgz` (`bash server/pack_final.sh` on the laptop; about 0.8 GB with the GLiNER model) into `~/attribute-extraction` and untar it there. It puts `models/gliner_medium-v2.1` and `models/deberta-v3-base` (config + tokenizer) in the repo; `env.sh` exports `CHK_MODELS=<repo>/models`.

```bash
cd ~/attribute-extraction
tar xzf v56_data.tgz
bash server/setup_gliner.sh      # points gliner_config.json at models/deberta-v3-base, then loads GLiNER on the CPU
```

The last line must be `gliner ok` (one-line check: `$PY -c "from gliner import GLiNER; GLiNER.from_pretrained('$CHK_MODELS/gliner_medium-v2.1', local_files_only=True); print('gliner ok')"` after `source server/env.sh`). bge-m3 is not in `models/`: it comes from the Hugging Face cache of step 5.

The setup is done. Next: `server/README.md`.
