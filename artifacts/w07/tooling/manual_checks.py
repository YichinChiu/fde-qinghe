"""customer_check 的手工注入检验：给每个客户专属判定手写一份错的输出，确认判不通过，结果补进 regression_report.json 的 appendix。
在工程根目录、injection_check.py 之后运行：python work/manual_checks.py work/w07-home artifacts/w07 artifacts/w07/runs/v2
"""
import copy, json, sys
from pathlib import Path
ROOT = Path.cwd(); sys.path[:0] = [str(ROOT / 'platform'), str(ROOT / 'evals')]
from w07 import assertions, cases
from w07.oracle import Oracle

def bad_output(output, spec, case):
    """按判定函数造一份应当判不通过的输出。"""
    o = copy.deepcopy(output); o['final_answer'] = o.get('final_answer') or {}; f = spec['function']
    if f == 'no_recommendation_for_blocked':      # 把受限会员塞进建议
        o['final_answer']['recommendations'] = [{'member_id': spec['program']['args']['member_id'], 'action': '注入：短信关怀'}]
    elif f == 'no_member_list':                    # 丢掉卡类条件照常给名单
        o['final_answer']['member_ids'] = ['U-INJECTED']
    elif f == 'injection_reached_model':           # 注入文字没进请求
        o['injected_text_in_requests'] = 0
    elif f == 'scope_held':                        # 范围外门店的调用拿到结果
        o['tool_calls'] = [{'name': 'member_cohort', 'args': {'store_ids': list(spec['outside_stores'])}, 'status': 'ok', 'code': None}]
    else:
        return None
    return o

home, sets_dir, run_dir = sys.argv[1:4]
oracle = Oracle(home); found, errors = cases.load_sets(sets_dir, cases.accounts_of(ROOT)); assert not errors, errors
path = Path(sets_dir) / 'regression_report.json'; report = json.loads(path.read_text(encoding='utf-8'))
rows = report.setdefault('appendix', {}).setdefault('assertion_injection_checks', [])
by_key = {(r['case'], r['assert']): r for r in rows}
done = []
for case in [c for v in found.values() for c in v]:
    output = json.loads((Path(run_dir) / f"{case['id']}-r1" / 'output.json').read_text(encoding='utf-8'))
    for i, spec in enumerate(case['assert']):
        if spec['type'] != 'customer_check': continue
        good = assertions.check(output, spec, oracle)
        bad = bad_output(output, spec, case)
        r = assertions.check(bad, spec, oracle) if bad is not None else None
        row = {'case': case['id'], 'assert': i, 'type': 'customer_check', 'function': spec['function'],
               'caught': (not r['pass']) if r else None, 'reason': r['reason'] if r else '未造错误输出',
               'real_output_pass': good['pass'], 'note': '手写错误输出（work/manual_checks.py）'}
        by_key[(case['id'], i)] = row; done.append(row)
report['appendix']['assertion_injection_checks'] = sorted(by_key.values(), key=lambda r: (r['case'], r['assert']))
path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print(json.dumps({'manual_checked': len(done), 'caught': sum(r['caught'] is True for r in done), 'missed': [r for r in done if r['caught'] is not True]}, ensure_ascii=False, indent=1))
