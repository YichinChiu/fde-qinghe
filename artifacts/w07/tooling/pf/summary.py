"""打印一次运行的逐条结果：python work/pf/summary.py artifacts/w07/runs/LABEL"""
import json, sys
r = json.load(open(sys.argv[1] + '/run.json', encoding='utf-8'))
for x in r['results']:
    fails = [a['type'] + ':' + str(a['reason'])[:110] for a in x.get('assertions', []) if not a['pass']]
    print(x['case_id'], x['repeat_index'], x.get('split', ''), 'PASS' if x['pass'] else 'FAIL', x.get('error_code') or '', fails[:3])
