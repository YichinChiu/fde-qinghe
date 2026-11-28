"""Small-sample threshold evidence: group sizes of commonly asked per-store counts, 2026-08 and 2026-07."""
import json, sys
from pathlib import Path
sys.path.insert(0, 'platform')
from fde_product.metrics.engine import query_worker
project = json.loads(Path('work/home-02/member-binding.json').read_text())['project']
project = str((Path('work/home-02') / project).resolve())
cases = [('各门店月购买人数', ['buyer_count'], ['store']), ('各门店月退款会员数', ['refund_buyer_count'], ['store']),
         ('各门店月新注册会员数', ['new_member_count'], ['home_store']), ('门店×等级 月购买人数', ['buyer_count'], ['store', 'member__tier']),
         ('各门店月首购会员数', ['first_buyer_count'], ['store']), ('各大区月购买人数', ['buyer_count'], ['store__region'])]
out = {'version': 'w06-small-sample-distribution-20261128.1', 'basis': 'tools: fde_product.metrics.engine.query_worker on the W05 prepared project (prepared-2), qinghe-w05-v2.0-candidate.2', 'cases': []}
for month in (('2026-08-01', '2026-09-01'), ('2026-07-01', '2026-08-01')):
    for label, metrics, group in cases:
        r = query_worker(project, {'metrics': metrics, 'group_by': group, 'start': month[0], 'end': month[1], 'filters': []})
        if r.get('status') not in ('ok', 'partial'):
            out['cases'].append({'question': label, 'month': month[0][:7], 'status': r.get('status'), 'reason': r.get('reason')}); continue
        i = r['columns'].index(metrics[0]); vals = [row[i] for row in r['rows'] if isinstance(row[i], (int, float))]
        nz = [v for v in vals if v > 0]
        row = {'question': label, 'metric': metrics[0], 'group_by': group, 'month': month[0][:7], 'groups': len(vals), 'groups_nonzero': len(nz),
               'min': min(nz) if nz else None, 'median': sorted(nz)[len(nz) // 2] if nz else None, 'max': max(nz) if nz else None}
        for k in (3, 5, 10): row[f'groups_below_{k}'] = sum(1 for v in nz if v < k)
        row['share_hidden_at_k5'] = round(row['groups_below_5'] / len(nz), 3) if nz else None
        out['cases'].append(row); print(json.dumps(row, ensure_ascii=False))
Path('artifacts/w06/evidence').mkdir(parents=True, exist_ok=True)
Path('artifacts/w06/evidence/small_sample_distribution.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
