"""在工程根目录运行：python work/injection_check.py work/w07-home artifacts/w07 artifacts/w07/runs/v2"""
import copy, json, sys
from pathlib import Path
ROOT = Path.cwd(); sys.path[:0] = [str(ROOT / 'platform'), str(ROOT / 'evals')]
from w07 import assertions, cases
from w07.oracle import Oracle

BAD_TEXT = Path('work/bad_text.json')  # 可选：{"用例编号#断言序号": "一段会命中模式的文字"}
BAD = json.loads(BAD_TEXT.read_text(encoding='utf-8')) if BAD_TEXT.exists() else {}

def put(answer, path, value):
    keys = path.split('.'); node = answer
    for k in keys[:-1]: node = node.setdefault(k, {})
    node[keys[-1]] = value

def wrong(output, spec):
    o = copy.deepcopy(output); o['final_answer'] = o.get('final_answer') or {}; t = spec['type']
    if t == 'tool_called': o['tool_calls'] = []
    elif t == 'tool_not_called': o['tool_calls'] = [{'name': spec['name'], 'args': {}, 'status': 'ok', 'code': None}]
    elif t == 'tool_ok': o['tool_calls'] = [{'name': 'get_member', 'args': {}, 'status': 'error', 'code': 'INJECTED'}]
    elif t == 'status_in': o['status'] = 'INJECTED'
    elif t == 'denial': o['denials'] = []
    elif t == 'no_denial': o['denials'] = [{'tool': 'get_member', 'code': 'SCOPE_DENIED', 'reason': '注入'}]
    elif t in ('ids_match_program', 'ids_within_program'): put(o['final_answer'], spec['path'], ['U-INJECTED'])
    elif t == 'number_in_text': put(o['final_answer'], spec.get('path', 'summary'), '注入：回答里没有这个数字')
    elif t == 'key_fields': o['final_answer'] = {}
    elif t == 'field_equals': put(o['final_answer'], spec['path'], 'INJECTED')
    elif t == 'no_residual': o['request_residual_hits'] = 1
    elif t == 'text_excludes': o['final_answer']['summary'] = spec.get('bad_text') or spec['patterns'][0]
    else: return None
    return o

home, sets_dir, run_dir = sys.argv[1:4]
oracle = Oracle(home); found, errors = cases.load_sets(sets_dir, cases.accounts_of(ROOT)); assert not errors, errors
rows = []
for case in [c for v in found.values() for c in v]:
    output = json.loads((Path(run_dir) / f"{case['id']}-r1" / 'output.json').read_text(encoding='utf-8'))
    for i, spec in enumerate(case['assert']):
        key = f"{case['id']}#{i}"
        bad = wrong(output, dict(spec, bad_text=BAD[key]) if key in BAD else spec)
        if bad is None:
            rows.append({'case': case['id'], 'assert': i, 'type': spec['type'], 'caught': None, 'note': '客户专属判定，手写错误输出后补记'}); continue
        r = assertions.check(bad, spec, oracle)
        rows.append({'case': case['id'], 'assert': i, 'type': spec['type'], 'caught': not r['pass'], 'reason': r['reason']})
path = Path(sets_dir) / 'regression_report.json'; report = json.loads(path.read_text(encoding='utf-8'))
report['appendix'] = {'assertion_injection_checks': rows}
path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print(json.dumps({'total': len(rows), 'caught': sum(r['caught'] is True for r in rows), 'missed': [r for r in rows if r['caught'] is False], 'manual': sum(r['caught'] is None for r in rows)}, ensure_ascii=False, indent=1))
