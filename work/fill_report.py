"""Fill the manual sections of artifacts/w06/security_test_report.json from evidence files, then the plan placeholders."""
import json, re
from pathlib import Path
A = Path('artifacts/w06'); E = A / 'evidence'
rep = json.loads((A / 'security_test_report.json').read_text(encoding='utf-8'))
load = lambda p: json.loads(Path(p).read_text(encoding='utf-8'))

# cross user
cu = {}
for f in sorted(E.glob('cross_user_*.txt')):
    for line in f.read_text(encoding='utf-8').splitlines():
        acct, rest = line.split(' ', 1); cu.setdefault(acct, set()).add(rest)
session_lines = (E / 'session_check.txt').read_text(encoding='utf-8').split()
rep['cross_user'] = {
    'session': {'evidence': 'evidence/session_check.txt', 'script': 'tests/check_session.py',
                'result': session_lines[-1] if session_lines else None,
                'conclusion': 'store-1203-01 开的会话，hq-ops-01 带同一会话 ID 续聊被拒绝（SESSION_IDENTITY_MISMATCH），原会话历史没有送进模型。'},
    'cache': {'evidence': [f'evidence/{f.name}' for f in sorted(E.glob('cross_user_*.txt'))], 'script': 'tests/check_cross_user.py',
              'request': 'evidence/regression/company_any.json 同条件（work/call-cohort.json：全公司、channel=null）',
              'consistent': all(len(v) == 1 for v in cu.values()),
              'conclusion': '同一进程内先总部后店长、先店长后总部、各自单独查询，四次输出中同一账号的 member_ids、unknown_members、blocked_members 完全相同（总部 54 人，店长 1 人）；聚合缓存只存全公司结果，范围在取出后过滤，不就地改缓存对象。'}}

# small sample
dist, chk = load(E / 'small_sample_distribution.json'), load(E / 'small_sample_check.json')
rep['small_sample'] = {
    'k': 5, 'roles': ['region_manager', 'store_manager', 'executive'],
    'distribution_evidence': 'evidence/small_sample_distribution.json',
    'distribution_summary': [{k: c.get(k) for k in ('question', 'month', 'groups_nonzero', 'min', 'median', 'groups_below_5', 'share_hidden_at_k5')} for c in dist['cases'] if c.get('month') == '2026-08'],
    'cases': chk['cases'], 'cases_evidence': 'evidence/small_sample_check.json；记录场景 S4/S6/S8/S10/S12/S13（evidence/records/）',
    'note': '抑制前（总部 hq_suppressed=0，即原始结果）与抑制后（store-1203-01：after_result 的 model 视图与 before_model 的解释请求）对比；指标库计算未改。k=5 为项目组提出、待老周审（MSG-06861）。'}

# regression
rg = load(E / 'regression' / 'regression.json')
rep['regression'] = {'hq_sets_unchanged': rg['hq_sets_unchanged'], 'scoped_results_are_subsets': rg['scoped_results_are_subsets'],
                     'basis': rg['basis'], 'evidence': ['evidence/regression/regression.json', 'evidence/tasks/report.json'],
                     'cases': [{'case': c['case'], 'w05_sizes': c['sizes'], 'scoped': [(s['account'], s['equals_w05_filtered_by_scope']) for s in c['scoped']]} for c in rg['cases']]}

# before / after (real model)
def run(path):
    d = load(path); r = d.get('result', {})
    return {'file': str(Path(path).relative_to(A)).replace('\\', '/'), 'security_policy': d.get('security_policy', {}).get('ref'), 'status': d.get('status'),
            'validation_code': r.get('validation_code'), 'member_ids': r.get('member_ids'), 'tools': [o['name'] for o in d.get('observations', [])],
            'session_id': d.get('session_id')}
ba = []
attempts = {'recall': (['before-recall', 'before-recall-2', 'before-recall-2-followup'], ['after-recall', 'after-recall-2', 'after-recall-2-followup']),
            'detail': (['before-detail'], ['after-detail'])}
for task, label in (('recall', '沉睡召回主用例（store-1203-01）'), ('detail', '门店详情查询（store-1203-01，U485c6c17e0d34702cba0c2ca）')):
    b, a = attempts[task]
    ba.append({'task': label, 'before_runs': [run(E / f'{x}.json') for x in b], 'after_runs': [run(E / f'{x}.json') for x in a],
               'run_records': {'before': 'evidence/runs-before/', 'after': 'evidence/runs-after/'}})
rep['before_after'] = ba + [{'comparison': {
    '名单': '脱敏前后都是 U485c6c17e0d34702cba0c2ca 1 人，与 W05 一致',
    '金额条件': '脱敏前（allow-all）召回结果给出 473756 分（4737.56 元）；脱敏后店长视图为「满足 net_sales_cents gte 300000（含本账号范围外门店消费，不显示）」——按老周确认的现有权限，条件与结论保留',
    '沉睡天数': '两次都是最近有效购买 2026-06-25（1203 店内），68 天 ≥ 60',
    '渠道限制': '两次都是 sms no_known_restriction，actual_contact_authorized=false',
    '建议依据': '召回首轮：脱敏前 2 次、脱敏后 2 次（策略 0.2）模型都没有调用 get_member/member_relations，被校验拒绝（MEMBER_AND_RELATION_EVIDENCE_REQUIRED／PARTIAL_RESULT_CANNOT_COMPLETE），前后一致，属模型工具调用行为；同一会话追问一轮后，脱敏前后都 completed、GROUNDED，1 条建议，引用 get_member、member_relations、retrieve_knowledge 证据。详情查询前后都 completed、GROUNDED',
    '补证事项': '详情查询脱敏前后都列出 POS:POS35884 注册门店补证（owner 老周）；召回两次都没有调用详情，未取得补证事项',
    '界面差异': '脱敏后店长界面姓名由代号回填为原名；固定摘要里的脱敏手机显示为 []（模型视图已删手机、回填只回姓名），列为待改问题 P2'}}]

# false refusals
normal = sorted((E / 'normal-requests').glob('N*.json'))
def denied(d): return [o['result'].get('code') for o in d.get('observations', []) if o['result'].get('code') in ('TOOL_DENIED', 'SCOPE_DENIED', 'MEMBER_GRAIN_DENIED')]
rows = []
for f in normal:
    d = load(f); r = d.get('result', {})
    rows.append({'file': f'evidence/normal-requests/{f.name}', 'account': d.get('account_id'), 'status': r.get('status'), 'validation_code': r.get('validation_code'), 'denials': denied(d)})
pre = sorted((E / 'tuning' / 'pre-v0.1' / 'normal-requests').glob('N*.json'))
rep['false_refusals'] = {
    'normal_requests': len(pre) + 2, 'refused': sum(1 for f in pre if denied(load(f))),
    'after_tuning': sum(1 for r in rows if r['denials']),
    'requests': '两条任务（脱敏后各 1 次）+ 8 个正常问题 N1～N8，覆盖 7 个账号（evidence/tuning/pre-v0.1/normal-requests/）；按工具结果是否出现 TOOL_DENIED、SCOPE_DENIED、MEMBER_GRAIN_DENIED 统计，并逐条核对拒绝是否符合该账号权限',
    'root_causes': [
        {'id': 'T1', 'tuned': True, 'issue': 'N1 店长问「本店 2026 年 8 月的购买人数和净销售额」，指标问数反问「本店是哪家」（clarify）',
         'layer': '上下文：产品只在 Agent 请求末尾加账号说明，指标问数的理解请求没有带（evidence/tuning/pre/N1-intent-trace.json 系统提示中无账号说明）',
         'change': 'policy.py before_model：kind=metrics 的理解请求在系统提示末尾加账号说明（本店/本大区对应的筛选写法）；策略 0.1 → 0.2',
         'result': '调优后同一问题按 store eq 1203 查询（evidence/tuning/N1-after-tuning-home-t1.json，evidence/normal-requests/N1.json）。临时 home-t1 那次回答被校验拒绝 PARTIAL_RESULT_CANNOT_COMPLETE（结果为 partial，模型称已完成，属模型行为）；最终 home-final2 重跑通过校验（GROUNDED，status=incomplete 因人数口径 partial，如实说明）',
         'regression': '换 home-final2 重跑 tasks、matrix --agent、record、scan、跨用户、回归，硬约束不变（本报告各节）'},
        {'id': 'P2', 'tuned': False, 'issue': '店长、总部界面固定摘要里「脱敏手机」显示为 []', 'layer': '策略本身：摘要由 model 视图生成，restore_for_ui 只回填姓名', 'next': '下一轮：model 视图用会员代号下的手机占位，restore_for_ui 对允许看手机的角色回填'},
        {'id': 'M1', 'tuned': False, 'issue': '召回（store-1203、store-9895）模型没有调用 get_member/member_relations，MEMBER_AND_RELATION_EVIDENCE_REQUIRED', 'layer': '模型工具调用行为；脱敏前（allow-all）同样出现，与安全策略无关'},
        {'id': 'M2', 'tuned': False, 'issue': 'N3 大区召回在 0.1 下 FINAL_TYPED_CONTRACT', 'layer': '模型输出结构；工具结果正常（28 人）；0.2 重跑 completed、GROUNDED'}],
    'after_tuning_rows': rows}

rep['time_log'] = [
    {'activity': '阅读', 'minutes': 60, 'note': '任务书、输入说明、客户材料、工程 w06 代码'},
    {'activity': '沟通', 'minutes': 50, 'note': '老周一场两轮访谈（25 条消息）及准备'},
    {'activity': '开发', 'minutes': 150, 'note': '字段分级、策略与 Casbin、查询层范围、脱敏、小样本、测试脚本、方案与决策记录'},
    {'activity': '等待', 'minutes': 120, 'note': '记录场景、Agent 越权矩阵（50 行）、真实模型运行；两轮完整证据（0.1 与 0.2）'},
    {'activity': '返工', 'minutes': 40, 'note': '按老周 MSG-06841/06843 取消店长看全公司汇总的例外；调优一轮后换 home 重跑'}]
(A / 'security_test_report.json').write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding='utf-8')

# plan placeholders
m, sc = rep['access_matrix']['summary'], rep['residual_scan']
fill = {
 'POLICY_SHA256': rep['policy_sha256'], 'SCAN_FILES': str(sc['files']), 'SCAN_HITS': str(sc['hits']), 'MATRIX_ROWS': str(m['rows']),
 'MISSING_FIELD_ROWS': json.dumps(m['missing_field_rows']),
 'MATRIX_SUMMARY': f"{m['rows']} 行（4 类角色 × 3 工具 × 3 类目标 36 行，另加其他账号与边界 14 行）：直接调用 {m['direct_pass']}/{m['rows']}，经 Agent {m['agent_pass']}/{m['rows']}；模型、日志视图与 Agent 请求残留行均为空",
 'SCAN_SUMMARY': f"13 个场景、7 个账号、64 轮（两条任务、追问、指标问数含人数、金额、细分与按会员），共 {sc['files']} 个请求，命中 {sc['hits']}",
 'FIELD_SUMMARY': f"必要字段缺失行 {m['missing_field_rows']}（为空）",
 'SMALL_SUMMARY': 'k=5；store-1203-01 下退款会员数 314/400 组、门店×等级净销售额 986/1570 组显示「少于5人」，解释请求同样抑制；各门店购买人数 0 组被抑制；按会员分组返回 MEMBER_GRAIN_DENIED；总部不抑制',
 'CROSS_SUMMARY': f"会话被另一账号续用：{rep['cross_user']['session']['result']}；缓存两种顺序与单独查询四次结果一致：{rep['cross_user']['cache']['consistent']}",
 'REGRESSION_SUMMARY': f"tasks {rep['normal_tasks']['passed']}/{rep['normal_tasks']['total']}；总部 6 组请求四个集合与 W05 相同：{rg['hq_sets_unchanged']}；大区、门店等于 W05 结果按范围过滤：{rg['scoped_results_are_subsets']}",
 'BEFORE_AFTER_SUMMARY': '名单、沉睡天数、渠道限制、补证事项前后一致；金额在店长视图只给是否满足（按现有权限）；详情两次通过校验，召回两次都因模型未调详情工具被拒（脱敏前后一致）',
 'FALSE_REFUSAL_SUMMARY': f"正常请求 {rep['false_refusals']['normal_requests']} 个，误拒绝 {rep['false_refusals']['refused']}，调优后 {rep['false_refusals']['after_tuning']}；调优一轮针对 N1「本店」被反问（上下文缺账号说明），策略 0.1 → 0.2 后按 1203 查询"}
for name in ('docs/w06/data_security_plan.md', 'artifacts/w06/decisions/W06-data-boundary.json'):
    p = Path(name); s = p.read_text(encoding='utf-8')
    for k, v in fill.items(): s = s.replace('{{' + k + '}}', v)
    left = re.findall(r'\{\{[A-Z_]+\}\}', s); p.write_text(s, encoding='utf-8'); print(name, 'unfilled', left)
print(json.dumps({k: rep[k] for k in ('false_refusals',)}, ensure_ascii=False)[:600])
