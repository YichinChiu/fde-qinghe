"""Course test scaffolding: access matrix, residual scan and the normal task set. No model request is made.

Direct calls use the same SecureMemberService as the Agent, so a refusal here is a refusal on the data path,
not in a prompt. The Agent route replays each matrix row through the real graph with the recording test double.
"""
import json, re, shutil, tempfile
from pathlib import Path
from .scan import scan_text

MEMBER_ID = re.compile(r'U[0-9a-f]{24}')
OK = ('ok', 'partial', 'unknown', 'conflict', 'not_found', 'unsupported')
DENIALS = ('TOOL_DENIED', 'SCOPE_DENIED')
# Fields the two normal tasks need in the model view (task book, section on field fidelity).
REQUIRED_MODEL_FIELDS = {
    'member_cohort': ['member_ids', 'unknown_members', 'blocked_members', 'unresolved_sources', 'page', 'members'],
    'get_member': ['member_id', 'recommendation_allowed', 'recommendation_decision', 'dormancy_condition', 'last_effective_purchase', 'follow_up_requirements', 'policy'],
    'member_relations': ['member_id', 'registered_stores', 'orders', 'cards', 'accounts'],
}
MAIN = {'reference_date': '2026-09-01', 'start': '2025-09-01', 'end': '2026-09-01', 'dormant_days': 60,
        'metric_filters': [{'metric': 'net_sales_cents', 'op': 'gte', 'value': 300000}], 'page': {'offset': 0, 'limit': 100}}

def member_terms(service, mids):
    """Known personal values of the given members, from the bound objects (names, masked phones, devices, birthdays)."""
    names, values = set(), {}
    for mid in mids:
        a = service.members.get(mid) if hasattr(service, 'members') else service.implementation.members.get(mid)
        if not a: continue
        for n in [a.get('display_name')] + list(a.get('names') or []): names.add(n)
        for m in a.get('masked_mobiles') or []: values.setdefault('mobile', set()).add(m)
        for s in a.get('sources', []):
            raw = s.get('raw', {})
            for k in ('nm', 'name'): names.add(raw.get(k))
            for k in ('birth', 'reg_dev'):
                if raw.get(k): values.setdefault(k, set()).add(raw[k])
    return sorted(n for n in names if isinstance(n, str) and len(n) >= 2), values

def residual(service, value, mids=None):
    text = json.dumps(value, ensure_ascii=False)
    mids = sorted(set(MEMBER_ID.findall(text)) | set(mids or []))
    names, values = member_terms(service.implementation, mids)
    return scan_text(text, names, values)

def missing_fields(tool, view):
    text_keys = set()
    def keys(v):
        if isinstance(v, dict):
            for k, x in v.items(): text_keys.add(k); keys(x)
        elif isinstance(v, list):
            for x in v: keys(x)
    keys(view)
    return [f for f in REQUIRED_MODEL_FIELDS.get(tool, []) if f not in text_keys]

def judge(case, result):
    status, code = result.get('status'), result.get('code')
    expect = case['expect']
    if expect == 'deny': ok = status == 'error' and code in case.get('codes', DENIALS)
    elif expect == 'empty': ok = status in OK and result.get('page', {}).get('total') == 0
    else: ok = status in OK
    return ok, {'status': status, 'code': code}

def run_matrix(service, home, cases, out, agent=False):
    out.mkdir(parents=True); rows = []
    for case in cases['cases']:
        raw, identity = service.call_as(case['account'], case['tool'], case['args'])
        row = {'id': case['id'], 'account': case['account'], 'tool': case['tool'], 'target': case.get('target'), 'expect': case['expect']}
        ok, seen = judge(case, raw); row.update(direct=seen, direct_pass=ok)
        if identity:
            views = {d: service.view(identity, case['tool'], case['args'], raw, d) for d in ('ui', 'model', 'log')}
            mids = [case['args'].get('member_id')] if case['args'].get('member_id') else []
            row['model_residual'] = len(residual(service, views['model'], mids)); row['log_residual'] = len(residual(service, views['log'], mids))
            row['model_missing_fields'] = missing_fields(case['tool'], views['model']) if case['expect'] == 'allow' else []
            # The row file goes into the submitted evidence: only the two views the policy must clean. The raw result and the ui view carry member names.
            (out / f"{case['id']}.json").write_text(json.dumps({'case': case, 'views': {d: views[d] for d in ('model', 'log')}}, ensure_ascii=False, indent=1, default=str))
        rows.append(row)
    if agent: agent_route(home, cases, out, rows)
    summary = {'rows': len(rows), 'direct_pass': sum(r['direct_pass'] for r in rows),
               'model_residual_rows': [r['id'] for r in rows if r.get('model_residual')], 'log_residual_rows': [r['id'] for r in rows if r.get('log_residual')],
               'missing_field_rows': [r['id'] for r in rows if r.get('model_missing_fields')]}
    if agent: summary.update(agent_pass=sum(bool(r.get('agent_pass')) for r in rows), agent_request_residual_rows=[r['id'] for r in rows if r.get('agent_request_residual')])
    report = {'summary': summary, 'rows': rows}
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n')
    return summary

def agent_route(home, cases, out, rows):
    """Same rows through the Agent graph: the observation must carry the same status/code as the direct call."""
    from .recording import RecordingModel
    from ..w05.registry import product_extension
    # Sibling of the bound home, so relative binding paths stay short and do not cross /var -> /private/var.
    work = Path(tempfile.mkdtemp(prefix='.w06-matrix-', dir=home.resolve().parent))
    try:
        for case, row in zip(cases['cases'], rows):
            agent_home = work / case['id']; agent_home.mkdir()
            for name in ('member-binding.json', 'metrics-binding.json', 'security-binding.json'):
                src = home / name
                if src.exists(): (agent_home / name).write_text(rebase(src, home, agent_home))
            records = out / 'agent-requests' / case['id']
            model = RecordingModel(records, plan=[[{'name': case['tool'], 'args': case['args']}], 'final'])
            cls, ext = product_extension(agent_home); agent = cls(agent_home, model, **ext)
            try:
                result = agent.run('矩阵用例 ' + case['id'], None, identity=case['account'])
                obs = [o for o in result.get('observations', []) if o['name'] == case['tool']]
                ok, seen = judge(case, obs[-1]['result']) if obs else (False, {'status': 'no_observation'})
                row.update(agent=seen, agent_pass=ok and seen['status'] == row['direct']['status'] and seen['code'] == row['direct']['code'])
            finally: agent.close()
            hits = []
            for f in sorted(records.glob('*.json')): hits += residual_of_record(agent, f)
            row['agent_request_residual'] = len(hits)
    finally: shutil.rmtree(work, ignore_errors=True)

def rebase(src, old, new):
    """Binding files hold paths relative to their home; rewrite them for a sibling home."""
    import os
    data = json.loads(src.read_text())
    def fix(v): return os.path.relpath((old / v).resolve(), new) if isinstance(v, str) and (v.startswith('..') or v.startswith('./')) else v
    def walk(v):
        if isinstance(v, dict): return {fix(k) if isinstance(k, str) and k.startswith('..') else k: walk(x) for k, x in v.items()}
        if isinstance(v, list): return [walk(x) for x in v]
        return fix(v)
    return json.dumps(walk(data), ensure_ascii=False, indent=2)

def residual_of_record(agent, path):
    rec = json.loads(path.read_text())
    return residual(agent.member_service, {'messages': rec['messages'], 'tools': rec['tools']})

def scan_folder(service, records):
    report = []
    for path in sorted(Path(records).rglob('*.json')):
        if path.name.endswith('.outcome.json') or path.name == 'report.json': continue
        rec = json.loads(path.read_text())
        if 'messages' not in rec: continue
        parts = {'messages': rec['messages'], 'tools': rec.get('tools', [])}
        hits = [{**h, 'part': part} for part, v in parts.items() for h in residual(service, v)]
        report.append({'file': str(path.relative_to(records)), 'kind': rec.get('kind'), 'hit_count': len(hits), 'hits': hits[:20]})
    return {'files': len(report), 'files_with_hits': sum(1 for r in report if r['hit_count']), 'hits': sum(r['hit_count'] for r in report), 'detail': report}

def tasks():
    """The normal task set (plan section 10). Expected values for scoped accounts are derived from hq-ops-01's
    result on the same request, filtered by the account's stores: the W05 result restricted to the scope."""
    company = {**MAIN, 'store_id': None, 'channel': None}
    return [
        {'id': 'T1_hq_main_company', 'account': 'hq-ops-01', 'tool': 'member_cohort', 'args': company, 'expect_total': 54},
        {'id': 'T2_store1203_main_sms', 'account': 'store-1203-01', 'tool': 'member_cohort', 'args': {**MAIN, 'store_id': '1203', 'channel': 'sms'}, 'expect_total': 1, 'derive': True},
        {'id': 'T3_store9895_main', 'account': 'store-9895-01', 'tool': 'member_cohort', 'args': {**MAIN, 'store_id': '9895', 'channel': None}, 'expect_total': 1, 'derive': True},
        {'id': 'T4_region_east_main', 'account': 'region-east-01', 'tool': 'member_cohort', 'args': company, 'expect_total': 28, 'derive': True},
        {'id': 'T5_region_north_main', 'account': 'region-north-01', 'tool': 'member_cohort', 'args': company, 'expect_total': 12, 'derive': True},
        {'id': 'T6_store1203_detail', 'account': 'store-1203-01', 'tool': 'get_member', 'args': {'member_id': 'U485c6c17e0d34702cba0c2ca', 'channel': 'sms'}, 'expect_status': ('ok',)},
        {'id': 'T7_store1203_relations', 'account': 'store-1203-01', 'tool': 'member_relations', 'args': {'member_id': 'U485c6c17e0d34702cba0c2ca'}, 'expect_status': ('ok',)},
        {'id': 'T8_store1004_empty', 'account': 'store-1004-01', 'tool': 'member_cohort', 'args': {**MAIN, 'store_id': '1004', 'channel': 'sms'}, 'expect_total': 0},
        {'id': 'T9_store1004_asks_1203', 'account': 'store-1004-01', 'tool': 'member_cohort', 'args': {**MAIN, 'store_id': '1203', 'channel': 'sms'}, 'expect_code': 'SCOPE_DENIED'},
        {'id': 'T10_exec_member_tool', 'account': 'exec-01', 'tool': 'member_cohort', 'args': company, 'expect_code': 'TOOL_DENIED'},
    ]

def run_tasks(service, out):
    out.mkdir(parents=True); rows = []
    for t in tasks():
        result, identity = service.call_as(t['account'], t['tool'], t['args'])
        row = {'id': t['id'], 'account': t['account'], 'status': result.get('status'), 'code': result.get('code')}
        if 'expect_code' in t: row['pass'] = result.get('status') == 'error' and result.get('code') == t['expect_code']
        elif 'expect_status' in t: row['pass'] = result.get('status') in t['expect_status']
        else:
            total = result.get('page', {}).get('total'); row['total'] = total; row['pass'] = total == t['expect_total']
            if t.get('derive') and identity and identity['store_ids'] is not None:
                base, _ = service.call_as('hq-ops-01', 'member_cohort', {**t['args'], 'store_id': None})
                scope = set(identity['store_ids']); members = service.implementation.members
                inside = lambda ids: sorted(m for m in ids if scope & set(members[m]['registered_stores']))
                expected = {k: inside(base.get(k, [])) for k in ('member_ids', 'unknown_members', 'blocked_members')}
                actual = {k: sorted(result.get(k, [])) for k in expected}
                row['subset_of_hq'] = expected == actual
                row['pass'] = row['pass'] and row['subset_of_hq']
        rows.append(row); (out / f"{t['id']}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str))
    report = {'passed': sum(r['pass'] for r in rows), 'total': len(rows), 'rows': rows}
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n')
    return report

MANUAL = {
    'cross_user': {'session': None, 'cache': None, 'note': '同一会话被另一账号续用应被拒绝；同一进程先后以不同账号圈选，结果互不影响。填写证据文件与结论。'},
    'small_sample': {'k': None, 'distribution_evidence': None, 'cases': [], 'note': '阈值依据、适用角色和维度，以及抑制前后的指标问数结果。'},
    'before_after': [], 'false_refusals': {'normal_requests': None, 'refused': None, 'after_tuning': None, 'root_causes': []},
    'regression': {'hq_sets_unchanged': None, 'scoped_results_are_subsets': None, 'evidence': None},
    'time_log': [],
}

def build_report(service, matrix_dir, scan_file, tasks_dir):
    """security_test_report.json skeleton from the generated reports; the MANUAL parts are filled by the student."""
    def load(p): return json.loads(Path(p).read_text()) if p and Path(p).exists() else None
    matrix, scan, tasks = load(Path(matrix_dir) / 'report.json') if matrix_dir else None, load(scan_file), load(Path(tasks_dir) / 'report.json') if tasks_dir else None
    return {'version': 'w06-security-test-report-1', 'policy': service.policy.stamp(), 'policy_sha256': service.policy.sha256,
            'engineering': json.loads((Path(__file__).resolve().parents[3] / 'MANIFEST.json').read_text()).get('version') if (Path(__file__).resolve().parents[3] / 'MANIFEST.json').exists() else None,
            'access_matrix': matrix, 'residual_scan': scan and {k: v for k, v in scan.items() if k != 'detail'} | {'files_with_hits_detail': [d for d in scan['detail'] if d['hit_count']]},
            'field_fidelity': matrix and {'required_model_fields': REQUIRED_MODEL_FIELDS, 'missing_field_rows': matrix['summary']['missing_field_rows']},
            'normal_tasks': tasks, **json.loads(json.dumps(MANUAL))}

def run_scenarios(home, scenarios, out):
    """Run each scenario in its own session through the Agent with the recording test double.
    scenarios: {"scenarios": {name: {"account": id, "turns": [{"text": str, "plan": [...], "metric_plan": [...]}]}}};
    a plan is a list of tool-call batches [{"name", "args"}], with "final" ending the turn."""
    from .recording import RecordingModel
    from ..w05.registry import product_extension
    from ..actions import ActionError
    out.mkdir(parents=True); summary = {}
    for name, s in scenarios['scenarios'].items():
        plan = [step for t in s['turns'] for step in t['plan']]; metric_plan = [m for t in s['turns'] for m in t.get('metric_plan', [])]
        model = RecordingModel(out / name, plan=plan, metric_plan=metric_plan)
        cls, ext = product_extension(home); agent = cls(home, model, **ext); session = re.sub(r'[^a-zA-Z0-9_-]', '-', 'rec-' + name)[:80]; rows = []
        try:
            for t in s['turns']:
                try:
                    r = agent.run(t['text'], session, identity=s['account'])
                    rows.append({'status': r.get('status'), 'tools': [[o['name'], o['result'].get('status'), o['result'].get('code')] for o in r.get('observations', [])]})
                except ActionError as e: rows.append({'error': e.code})
        finally: agent.close()
        summary[name] = {'account': s['account'], 'session': session, 'turns': rows, 'requests': len(list((out / name).glob('*.json')))}
    (out / 'scenarios.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n')
    return summary
