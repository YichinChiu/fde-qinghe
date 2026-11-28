"""List files that contain member personal values (names, masked phones, birthdays, devices) of the members they mention."""
import re, sys
from pathlib import Path
sys.path.insert(0, 'platform')
from fde_product.w06.runtime import SecureMemberService
from fde_product.w06.testing import member_terms
from fde_product.w06.scan import scan_text

s = SecureMemberService(Path('work/home-final2') / 'member-binding.json')
MID = re.compile(r'U[0-9a-f]{24}')
hit = []
for root in (Path('artifacts/w06'), Path('customer/w06'), Path('docs/w06'), Path('work')):
    for p in root.rglob('*'):
        sp = p.as_posix()
        if not p.is_file() or p.suffix not in ('.json', '.md', '.txt', '.py', '.yaml', '.csv', '.log', '.jsonl') or '/home-' in sp or 'prepared' in sp:
            continue
        try:
            t = p.read_text(encoding='utf-8')
        except Exception:
            continue
        mids = sorted(set(MID.findall(t)))
        if not mids:
            continue
        names, values = member_terms(s.implementation, mids[:3000])
        h = scan_text(t, names, values)
        if h:
            hit.append(sp)
groups = {}
for f in hit:
    groups.setdefault('/'.join(f.split('/')[:4]), []).append(f)
for d, fs in sorted(groups.items()):
    print(d, len(fs), fs[:2])
Path('work/name-bearing-files.txt').write_text('\n'.join(hit), encoding='utf-8')
