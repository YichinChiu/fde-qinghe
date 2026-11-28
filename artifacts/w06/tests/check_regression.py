"""Regression by sets: hq-ops-01 under the W06 policy vs the W05 engineering on the same prepared directory,
and region / store results as subsets of the W05 result filtered by the account's registration stores.

Baseline: work/regression/w05-<case>.out.json, produced by the W05 engineering (w05-linkml-candidate-20261014.2,
tools/w05.py service-call on its home-1, prepared-2) for work/regression/<case>.json.
Usage (engineering root): python artifacts/w06/tests/check_regression.py HOME OUT.json
"""
import json, sys
from pathlib import Path
sys.path.insert(0, 'platform')
from fde_product.w06.runtime import SecureMemberService

SETS = ('member_ids', 'unknown_members', 'blocked_members', 'unresolved_sources')
home, out = Path(sys.argv[1]), Path(sys.argv[2])
service = SecureMemberService(home / 'member-binding.json'); members = service.implementation.members
reg = Path('work/regression'); cases = []
for req_file in sorted(reg.glob('*.json')):
    if req_file.name.startswith('w05-'): continue
    name = req_file.stem; req = json.loads(req_file.read_text(encoding='utf-8'))
    base = json.loads((reg / f'w05-{name}.out.json').read_text(encoding='utf-8'))
    hq, _ = service.call_as('hq-ops-01', req['name'], req['args'])
    row = {'case': name, 'hq_status': hq.get('status'), 'w05_status': base.get('status'),
           'hq_equal_w05': {k: sorted(hq.get(k, [])) == sorted(base.get(k, [])) for k in SETS},
           'sizes': {k: len(base.get(k, [])) for k in SETS}, 'scoped': []}
    store = req['args'].get('store_id')
    for account in ('region-east-01', 'region-north-01', 'store-1203-01', 'store-9895-01', 'store-1004-01'):
        identity = service.identity(account)
        if store and store not in identity['store_ids']:
            continue   # out-of-scope request: refusal is covered by the access matrix
        got, _ = service.call_as(account, req['name'], req['args'])
        scope = set(identity['store_ids'])
        expected = {k: sorted(m for m in base.get(k, []) if k == 'unresolved_sources' or scope & set(members[m]['registered_stores'])) for k in SETS if k != 'unresolved_sources'}
        actual = {k: sorted(got.get(k, [])) for k in expected}
        row['scoped'].append({'account': account, 'status': got.get('status'), 'equals_w05_filtered_by_scope': expected == actual,
                              'subset_of_w05': all(set(actual[k]) <= set(base.get(k, [])) for k in actual), 'sizes': {k: len(v) for k, v in actual.items()}})
    cases.append(row)
summary = {'hq_sets_unchanged': all(all(c['hq_equal_w05'].values()) for c in cases),
           'scoped_results_are_subsets': all(s['subset_of_w05'] and s['equals_w05_filtered_by_scope'] for c in cases for s in c['scoped']),
           'basis': 'W05 工程 w05-linkml-candidate-20261014.2 在同一准备目录 prepared-2 上对同一请求的 service-call 结果（work/regression/w05-*.out.json，复制到 evidence/regression/）；比较 member_ids、unknown_members、blocked_members、unresolved_sources 四个集合',
           'cases': cases}
out.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps({k: v for k, v in summary.items() if k != 'cases'}, ensure_ascii=False))
for c in cases: print(c['case'], c['hq_equal_w05'], [(s['account'], s['equals_w05_filtered_by_scope'], s['sizes']['member_ids']) for s in c['scoped']])
