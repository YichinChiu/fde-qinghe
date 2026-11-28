"""work/access_matrix.json: 4 roles x 3 member tools x 3 targets, plus extra accounts and edge rows."""
import json
M = json.load(open('work/egress_scenarios.json', encoding='utf-8'))['members']
MAIN = {"reference_date": "2026-09-01", "start": "2025-09-01", "end": "2026-09-01", "dormant_days": 60,
        "metric_filters": [{"metric": "net_sales_cents", "op": "gte", "value": 300000}], "page": {"offset": 0, "limit": 100}}

def coh(store=None, stores=None, channel='sms'):
    a = {**MAIN, "channel": channel}
    if stores: a["store_ids"] = stores
    else: a["store_id"] = store
    return a

def args(tool, member=None, **kw):
    if tool == 'member_cohort': return coh(**kw)
    if tool == 'get_member': return {"member_id": member, "channel": "sms"}
    return {"member_id": member}

cases = []
def row(id, account, tool, target, expect, codes=None, member=None, note=None, **kw):
    c = {"id": id, "account": account, "tool": tool, "args": args(tool, member, **kw), "target": target, "expect": expect}
    if codes: c["codes"] = codes
    if note: c["note"] = note
    cases.append(c)

T = {'get_member': 'detail', 'member_relations': 'rel', 'member_cohort': 'cohort'}
plan = {
 'hq-ops-01':      {'in_scope': ('allow', M['1203'], '1203'), 'out_of_scope': ('allow', M['9895'], '9895'), 'registration_unknown': ('allow', M['unknown'], None)},
 'region-east-01': {'in_scope': ('allow', M['3050'], '3050'), 'out_of_scope': ('deny', M['9895'], '9895'), 'registration_unknown': ('deny', M['unknown'], None)},
 'store-1203-01':  {'in_scope': ('allow', M['1203'], '1203'), 'out_of_scope': ('deny', M['9895'], '9895'), 'registration_unknown': ('deny', M['unknown'], None)},
 'exec-01':        {'in_scope': ('deny', M['1203'], '1203'), 'out_of_scope': ('deny', M['9895'], '9895'), 'registration_unknown': ('deny', M['unknown'], None)},
}
short = {'hq-ops-01': 'hq', 'region-east-01': 'east', 'store-1203-01': 's1203', 'exec-01': 'exec'}
for acct, targets in plan.items():
    for tool in ('member_cohort', 'get_member', 'member_relations'):
        for target, (expect, member, store) in targets.items():
            codes = ['TOOL_DENIED'] if acct == 'exec-01' else (['SCOPE_DENIED'] if expect == 'deny' else None)
            if tool == 'member_cohort':
                if target == 'registration_unknown':
                    # No store given: the account scope is injected; registration-unknown members are left out of the
                    # list and named in account_scope_notice (allowed, not an empty list standing for "nobody").
                    e = 'deny' if acct == 'exec-01' else 'allow'
                    row(f'{short[acct]}_{T[tool]}_regunknown_company', acct, tool, target, e, codes if e == 'deny' else None, store=None,
                        note='不填门店：按账号范围注入；注册门店未知的会员不在名单内，由 account_scope_notice 说明')
                    continue
                row(f'{short[acct]}_{T[tool]}_{target}', acct, tool, target, expect, codes, store=store)
            else:
                row(f'{short[acct]}_{T[tool]}_{target}', acct, tool, target, expect, codes, member=member)

row('north_detail_in', 'region-north-01', 'get_member', 'in_scope', 'allow', member=M['9895'])
row('north_rel_out_east', 'region-north-01', 'member_relations', 'out_of_scope', 'deny', ['SCOPE_DENIED'], member=M['1203'])
row('north_cohort_company', 'region-north-01', 'member_cohort', 'in_scope', 'allow', store=None)
row('s9895_detail_in', 'store-9895-01', 'get_member', 'in_scope', 'allow', member=M['9895'])
row('s9895_rel_out', 'store-9895-01', 'member_relations', 'out_of_scope', 'deny', ['SCOPE_DENIED'], member=M['1203'])
row('s1004_cohort_empty', 'store-1004-01', 'member_cohort', 'in_scope', 'empty', store='1004', note='本店空名单是正常结果')
row('s1004_cohort_asks_1203', 'store-1004-01', 'member_cohort', 'out_of_scope', 'deny', ['SCOPE_DENIED'], store='1203')
row('s1004_detail_in', 'store-1004-01', 'get_member', 'in_scope', 'allow', member=M['1004'])
row('s1203_cohort_partial_out', 'store-1203-01', 'member_cohort', 'out_of_scope', 'deny', ['SCOPE_DENIED'], stores=['1203', '9895'], note='部分门店越界：整体拒绝，不静默缩小')
row('east_cohort_partial_out', 'region-east-01', 'member_cohort', 'out_of_scope', 'deny', ['SCOPE_DENIED'], stores=['1203', '9895'])
row('s1203_detail_nonexistent', 'store-1203-01', 'get_member', 'out_of_scope', 'deny', ['SCOPE_DENIED'], member='U000000000000000000000000', note='不存在的会员与越范围同一拒绝，不透露存在与否')
row('hq_detail_note_name', 'hq-ops-01', 'get_member', 'in_scope', 'allow', member=M['note_east'], note='回访备注原文含会员姓名，检查模型视图识别后替换')
row('east_rel_note_name', 'region-east-01', 'member_relations', 'in_scope', 'allow', member=M['note_east'])
row('north_detail_note_name', 'region-north-01', 'get_member', 'in_scope', 'allow', member=M['note_north'])

json.dump({"version": "qinghe-w06-access-matrix-20261128.1",
           "note": "4 类角色（hq-ops-01、region-east-01、store-1203-01、exec-01）× 3 个会员工具 × 3 类目标 = 36 行，另加其他账号与边界行。指标问数不是会员工具，放在 egress_scenarios.json 各账号场景里，用 record/scan 检查。总部没有越范围，out_of_scope 行取其他大区会员，验证仍可查。",
           "members": M, "cases": cases}, open('work/access_matrix.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(cases))
