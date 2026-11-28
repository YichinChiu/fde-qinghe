"""In-process check of small-sample suppression on real metric results (no model call)."""
import json, sys
from pathlib import Path
sys.path.insert(0, 'platform')
from fde_product.w06.runtime import SecureMemberService
from fde_product.metrics.engine import query_worker
s = SecureMemberService(Path(sys.argv[1]) / 'member-binding.json'); pol = s.policy
store = s.identity('store-1203-01'); hq = s.identity('hq-ops-01')
out = []
for metrics, group in ((['refund_buyer_count'], ['store']), (['net_sales_cents'], ['store', 'member__tier']), (['buyer_count'], ['store']), (['net_sales_cents'], ['member'])):
    intent = {'metrics': metrics, 'group_by': group, 'start': '2026-08-01', 'end': '2026-09-01', 'filters': []}
    raw = query_worker(s.project, intent); raw = {**raw, 'intent': intent, 'answer': '示例解读'}
    v = pol.after_result(store, 'query_metrics', {'question': 'x'}, raw, 'model', None)
    h = pol.after_result(hq, 'query_metrics', {'question': 'x'}, raw, 'model', None)
    msgs = [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': json.dumps({'question': 'x', 'result': raw}, ensure_ascii=False)}]
    bm, _ = pol.before_model(store, json.loads(json.dumps(msgs)), [], None, 'metrics')
    sent = json.loads(bm[1]['content'])['result']
    small = sum(1 for r in raw.get('rows', []) if any(isinstance(x, (int, float)) and 0 < x < 5 for x in r[len(group):])) if metrics[0].endswith('count') else None
    row = {'metrics': metrics, 'group_by': group, 'rows': len(raw.get('rows', [])), 'raw_small_rows': small,
           'store_view': v.get('code') or v.get('small_sample_notice', {}).get('suppressed_rows'),
           'store_before_model_suppressed': sum(1 for r in sent.get('rows', []) if '少于5人' in r), 'store_before_model_rows': len(sent.get('rows', [])),
           'hq_suppressed': sum(1 for r in h.get('rows', []) if '少于5人' in r), 'store_answer': (v.get('answer') or '')[:60]}
    out.append(row); print(json.dumps(row, ensure_ascii=False))
Path('artifacts/w06/evidence/small_sample_check.json').write_text(json.dumps({'account_scoped': 'store-1203-01', 'account_hq': 'hq-ops-01', 'k': 5, 'cases': out}, ensure_ascii=False, indent=1), encoding='utf-8')
