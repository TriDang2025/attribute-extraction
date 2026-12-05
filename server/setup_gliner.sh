#!/usr/bin/env bash
# Server, once (SETUP.md step 8): point the GLiNER config at the local deberta-v3-base backbone and check that GLiNER loads.
set -euo pipefail
source "$(dirname "$0")/env.sh"
"$PY" - <<PYEOF
import json, os
from pathlib import Path
m = Path(os.environ["CHK_MODELS"])
cfg = m / "gliner_medium-v2.1" / "gliner_config.json"
d = json.loads(cfg.read_text(encoding="utf-8"))
d["model_name"] = str(m / "deberta-v3-base")
cfg.write_text(json.dumps(d, indent=2), encoding="utf-8")
from gliner import GLiNER
GLiNER.from_pretrained(str(m / "gliner_medium-v2.1"), local_files_only=True)
print("gliner ok")
PYEOF
