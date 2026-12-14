"""把 Promptfoo 每条运行的输出目录（out-NAME/编号-rN-随机后缀）复制到 runs/LABEL/编号-rN，与 run.py run 的布局一致。
用法（工程根目录）：python work/pf/collect.py work/pf/out-NAME artifacts/w07/runs/LABEL"""
import re, shutil, sys
from pathlib import Path
src, dst = Path(sys.argv[1]), Path(sys.argv[2]); seen = {}
for d in sorted(src.iterdir()):
    m = re.fullmatch(r'(.+-r\d+)-[0-9a-f]{6}', d.name)
    if not m or not (d / 'output.json').exists(): continue
    key = m.group(1); assert key not in seen, f'重复：{key} {seen[key]} {d.name}'; seen[key] = d.name
    if (dst / key).exists(): shutil.rmtree(dst / key)
    shutil.copytree(d, dst / key)
print(len(seen), 'dirs ->', dst)
