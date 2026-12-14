"""Make a Promptfoo tests.json and config. Usage (engineering root): python work/pf/gen.py SETS_DIR NAME CONCURRENCY [ID,ID,...]"""
import json, os, sys
from pathlib import Path
ROOT = Path.cwd(); sys.path[:0] = [str(ROOT / 'platform'), str(ROOT / 'evals')]
from w07 import cases as c
sets, name, conc = sys.argv[1], sys.argv[2], int(sys.argv[3])
s, e = c.load_sets(sets, c.accounts_of('.')); assert not e, e
only = set(sys.argv[4].split(',')) if len(sys.argv) > 4 else None
tests = c.to_promptfoo([x for v in s.values() for x in v if only is None or x['id'] in only])
(ROOT / 'evals/w07' / f'tests-{name}.json').write_text(json.dumps(tests, ensure_ascii=False), encoding='utf-8')
R = ROOT.as_posix()
cfg = f"""description: 青禾 Agent 三类评估集（{name}）
prompts:
  - '{{{{query}}}}'
providers:
  - id: file://provider.py
    label: qinghe-agent
    config:
      pythonExecutable: {R}/.venv/Scripts/python.exe
      home: {R}/{os.environ.get("W07_HOME", "work/w07-home")}
      out: {R}/work/pf/out-{name}
tests: file://tests-{name}.json
evaluateOptions:
  maxConcurrency: {conc}
"""
(ROOT / 'evals/w07' / f'promptfooconfig-{name}.yaml').write_text(cfg, encoding='utf-8')
print(len(tests), 'tests ->', f'evals/w07/tests-{name}.json')
