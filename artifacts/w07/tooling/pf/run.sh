#!/usr/bin/env bash
# 一次运行：生成配置 → Promptfoo 并行 4 条 → run.py import → 输出目录整理到 artifacts/w07/runs/LABEL
# 用法（工程根目录）：bash work/pf/run.sh LABEL [ID,ID,...]
set -u
LABEL=$1; IDS=${2:-}
R="$(pwd)"; PY="$R/.venv/Scripts/python.exe"; HOME_DIR=${W07_HOME:-work/w07-home}; export W07_HOME=$HOME_DIR
export PYTHONUTF8=1 FDE_MODEL_URL=http://127.0.0.1:8787/v1/chat/completions FDE_MODEL_NAME=gemini-4-argon FDE_MODEL_TIMEOUT=180 FDE_MODEL_MAX_TOKENS=32768
export PROMPTFOO_DISABLE_TELEMETRY=1 PROMPTFOO_PYTHON="$PY" FDE_W07_HOME="$R/$HOME_DIR"
export FDE_MODEL_KEY="$(tr -d '\r\n' < ~/.fde/gemini.key)"
rm -rf "work/pf/out-$LABEL" "artifacts/w07/runs/$LABEL"
"$PY" evals/w07/run.py validate --sets artifacts/w07 > /dev/null || { echo VALIDATE_FAILED; exit 1; }
"$PY" work/pf/gen.py artifacts/w07 "$LABEL" 4 $IDS
echo "start $(date)"
(cd evals/w07 && npx --yes promptfoo@0.122.2 eval --config "promptfooconfig-$LABEL.yaml" --no-cache -j 4 --output "$R/work/pf/$LABEL.json" > "$R/work/pf/$LABEL.log" 2>&1)
echo "pf_exit=$? end $(date)"
"$PY" evals/w07/run.py import --promptfoo "work/pf/$LABEL.json" --home "$HOME_DIR" --sets artifacts/w07 --out "artifacts/w07/runs/$LABEL" --label "$LABEL" > "work/pf/$LABEL-import.json" 2>&1
echo "import_exit=$?"
"$PY" work/pf/collect.py "work/pf/out-$LABEL" "artifacts/w07/runs/$LABEL"
echo DONE
