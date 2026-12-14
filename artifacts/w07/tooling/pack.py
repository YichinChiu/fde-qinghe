"""在工程根目录运行：python work/pack.py 输出文件 [额外路径 ...]"""
import sys, zipfile
from pathlib import Path
dest, extra = Path(sys.argv[1]), sys.argv[2:]
paths = [Path(p) for p in ['customer/w07', 'artifacts/w07', 'docs/w07/change_plan.md', *extra]]
files = sorted(f for p in paths for f in ([p] if p.is_file() else p.rglob('*')) if f.is_file() and '__pycache__' not in f.parts)
with zipfile.ZipFile(dest, 'x', zipfile.ZIP_DEFLATED) as z:
    for f in files: z.write(f, f.as_posix())
print(len(files), 'files ->', dest)
