# 小样本，人工构造，不是青禾记录；不改任何青禾订单或业务记录。
# E 组边界：59／60／61 天、全额退款／取消、弱线索、有效依据冲突、未知不等于许可。
# 运行：.venv/Scripts/python.exe work/tests/test_boundaries.py（在工程根目录）
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'platform'), str(ROOT / 'customer/w05')]
import duckdb
import solution
from fde_product.w05.features import recent_purchase
from fde_product.w05.identity import resolve

RESULTS = []
def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print(('PASS ' if cond else 'FAIL ') + name + (f'  {detail}' if detail else ''))

# ---- 1. 最近有效购买与 59/60/61 天（参考日 2026-09-01，阈值 60，gte）
con = duckdb.connect()
con.execute('create table raw_members(member_id varchar)')
con.execute('create table raw_orders(member_id varchar, ordered_at date, status varchar, paid_cents bigint, refund_cents bigint)')
samples = {
    'S59': [('2026-07-04', 'paid', 10000, 0)],           # 距参考日 59 天
    'S60': [('2026-07-03', 'paid', 10000, 0)],           # 60 天
    'S61': [('2026-07-02', 'paid', 10000, 0)],           # 61 天
    'SFULL': [('2026-08-20', 'paid', 10000, 10000),      # 近期全额退款不算有效购买
              ('2026-05-01', 'paid', 5000, 0)],
    'SCANCEL': [('2026-08-25', 'cancelled', 8000, 0),    # 近期取消不算
                ('2026-06-01', 'paid', 5000, 1000)],
    'SNONE': [('2026-08-10', 'paid', 3000, 3000)],       # 导出内没有有效购买
    'SREFDAY': [('2026-09-01', 'paid', 9000, 0),         # 参考日当天不含（半开区间）
                ('2026-06-15', 'paid', 9000, 0)],
}
for mid, rows in samples.items():
    con.execute('insert into raw_members values (?)', [mid])
    for d, st, p, r in rows:
        con.execute('insert into raw_orders values (?,?,?,?,?)', [mid, d, st, p, r])
dataset = {'coverage': ['2024-09-01', '2026-09-01'], 'id': 'boundary-sample'}
def rp(mid):
    return recent_purchase(con, dataset, {'member_id': mid, 'reference_date': '2026-09-01', 'dormant_days': 60})
r = rp('S59'); check('59 天不满足沉睡', r['dormant_days'] == 59 and r['is_dormant'] is False, str(r['dormant_days']))
r = rp('S60'); check('60 天满足沉睡（gte）', r['dormant_days'] == 60 and r['is_dormant'] is True, str(r['dormant_days']))
r = rp('S61'); check('61 天满足沉睡', r['dormant_days'] == 61 and r['is_dormant'] is True, str(r['dormant_days']))
r = rp('SFULL'); check('全额退款订单不算最近有效购买', r['last_effective_purchase'] == '2026-05-01', r['last_effective_purchase'])
r = rp('SCANCEL'); check('取消订单不算最近有效购买', r['last_effective_purchase'] == '2026-06-01', r['last_effective_purchase'])
r = rp('SNONE'); check('导出内无有效购买为 unknown，不是 0 天也不是沉睡', r['status'] == 'unknown' and r['is_dormant'] is None, r.get('code', ''))
r = rp('SREFDAY'); check('参考日当天订单不计入（含起点不含终点）', r['last_effective_purchase'] == '2026-06-15', r['last_effective_purchase'])
r = recent_purchase(con, {'coverage': ['2026-08-01', '2026-09-01'], 'id': 'x'}, {'member_id': 'S61', 'reference_date': '2026-09-01', 'dormant_days': 60})
check('覆盖不足时沉睡判断为 unknown', r['status'] == 'unknown' and r['code'] == 'DORMANCY_WINDOW_NOT_COVERED')

# ---- 2. 身份：弱线索、失效记录、有效依据冲突
crm_rows = [{'hy_id': 'A1', 'nm': '张三', 'mobile': '138****0001', 'lv': '金卡', 'reg_shop': '1001', 'tag': ''},
            {'hy_id': 'A2', 'nm': '张三', 'mobile': '138****0001', 'lv': '金卡', 'reg_shop': '1002', 'tag': ''},
            {'hy_id': 'A3', 'nm': '李四', 'mobile': '139****0002', 'lv': '普通', 'reg_shop': '1001', 'tag': ''},
            {'hy_id': 'A4', 'nm': '王五', 'mobile': '137****0003', 'lv': '银卡', 'reg_shop': '1003', 'tag': ''}]
pos_rows = [{'pos_member_id': 'P1', 'name': '李四', 'mobile': '139****0002'},
            {'pos_member_id': 'P2', 'name': '赵六', 'mobile': '136****0004'}]
accounts = [{'source_id': 'CRM:' + r['hy_id'], 'system': 'CRM', 'source_file': 'crm_member_export.csv', 'source_row': n,
             'registered_store': r['reg_shop'], 'raw': r} for n, r in enumerate(crm_rows, 1)]
accounts += [{'source_id': 'POS:' + r['pos_member_id'], 'system': 'POS', 'source_file': 'pos_member_export.csv', 'source_row': n,
              'registered_store': None, 'raw': r} for n, r in enumerate(pos_rows, 1)]
basis = [
    {'document_id': 'D1', 'source_accounts': 'POS:P1|CRM:A3'},
    {'document_id': 'D2', 'source_accounts': 'POS:P2|CRM:A4'},
    {'document_id': 'D3', 'source_accounts': 'CRM:A3|CRM:A4'},
    {'document_id': 'D4', 'source_accounts': 'POS:P1|CRM:A4'},
]
def mig(rid, pos, crm, status, row):
    return {'record_id': rid, 'pos_source_id': pos, 'crm_source_id': crm, 'status': status, 'valid_from': '2025-03-15',
            'valid_until': '2026-09-02', 'basis_file': 'business_basis.csv', 'basis_row': str(row),
            'basis_document_id': 'D%d' % row, 'replaces_record_id': '', 'summary': ''}
def rev(rid, left, right, conclusion, row):
    return {'record_id': rid, 'left_source_id': left, 'right_source_id': right, 'conclusion': conclusion, 'status': 'current',
            'valid_from': '2026-08-31', 'valid_until': '2026-09-02', 'basis_file': 'business_basis.csv', 'basis_row': str(row),
            'basis_document_id': 'D%d' % row, 'replaces_record_id': '', 'summary': ''}
sha = {'crm_member_export.csv': 'h1', 'pos_member_export.csv': 'h2'}
materials = {
    'reference_date': '2026-09-01', 'manifest': {'sha256': sha},
    'coverage': {'account_review': {'scope_files': list(sha), 'file_sha256': sha},
                 'operational_verification': {'scope_files': list(sha), 'file_sha256': sha, 'checked_topics': ['employee', 'abnormal_identity']}},
    'business_basis.csv': basis,
    # P1-A3 成功迁移；P2-A4 迁移失败；A3-A4 核查同一人；P1-A4 核查不同人（与前两条形成有效依据冲突）
    'migration_records.csv': [mig('M1', 'POS:P1', 'CRM:A3', 'success', 1), mig('M2', 'POS:P2', 'CRM:A4', 'failed', 2)],
    'account_review_records.csv': [rev('R1', 'CRM:A3', 'CRM:A4', 'same', 3), rev('R2', 'POS:P1', 'CRM:A4', 'different', 4)],
    'operational_verification.csv': [],
}
out = solution.identity_evidence(accounts, materials)
edges = {(e['left'], e['right']): e['relation'] for e in out['evidence']}
check('弱线索：A1／A2 同名同手机但无记录，不形成任何边', not any('CRM:A1' in k or 'CRM:A2' in k for k in edges))
check('失败迁移 M2 不形成边，并写入 findings', ('POS:P2', 'CRM:A4') not in edges and any(f['record_id'] == 'M2' for f in out['findings']))
check('P2 只有失败迁移，不列为已核实独立开户', 'POS:P2' not in out['verified_singletons'])
check('无边且在覆盖内的 A1、A2 列为独立开户（不因同名同手机合并）', {'CRM:A1', 'CRM:A2'} <= set(out['verified_singletons']))
mapping = resolve([a['source_id'] for a in accounts], out['evidence'], mapping_version=out['rule_version'], verified_singletons=out['verified_singletons'])
status = {m['source_id']: m['status'] for m in mapping}
check('有效依据冲突：P1-A3-A4 组件判 conflict，不强行合并', {status['POS:P1'], status['CRM:A3'], status['CRM:A4']} == {'conflict'}, str(status))
check('冲突同时写入客户发现', any(f['reason'] == 'VALID_EVIDENCE_CONFLICT' for f in out['findings']))
check('A1、A2 分别成为两个会员', len({m['member_id'] for m in mapping if m['source_id'] in ('CRM:A1', 'CRM:A2')}) == 2)

# ---- 3. 属性：缺失／占位不是冲突，注册门店不用购买门店填
recs = [accounts[2], accounts[4]]  # A3 + P1
recs_missing = [dict(accounts[0], raw=dict(crm_rows[0], nm='顾客')), dict(accounts[1], raw=dict(crm_rows[1], nm='NULL'))]
a = solution.member_attributes('UTEST', recs)
check('POS 无注册门店：registered_stores 只来自 CRM', a['registered_stores'] == ['1001'])
check('同名同手机不产生冲突', a['conflicts'] == [] and a['display_name'] == '李四')
a = solution.member_attributes('UTEST2', recs_missing)
check('“顾客”／NULL 是缺失，不作姓名也不算冲突', a['names'] == [] and a['display_name'] is None and not any(c['field'] == 'name' for c in a['conflicts']))
check('缺失原值仍保留在 sources', {s['raw_value'] for s in a['sources'] if s['field'] == 'nm'} == {'顾客', 'NULL'})

# ---- 4. 限制：未知不是许可，明确禁止不被解除
lim_materials = dict(materials)
lim_materials.update({
    'crm_member_export.csv': [dict(crm_rows[0], tag='勿打电话-投诉过'), crm_rows[1], crm_rows[2], crm_rows[3]],
    '小林工作账_勿扰名单.csv': [{'会员号': 'A2', '原因': '其他', '登记日期': '2024-11-13'}],
    '小林工作账_回访名单.csv': [], 'contact_scope_confirmation.csv': [],
    'operational_verification.csv': [],
})
p = solution.contact_constraints('UX', [accounts[0], accounts[1]], lim_materials, None)
check('电话明确禁止 + 短信只有不明原因：电话 blocked、短信 unknown', p['channels'] == {'telephone': 'blocked', 'sms': 'unknown'}, str(p['channels']))
check('有待核范围时 status=unknown，且不授权联系', p['status'] == 'unknown' and p['actual_contact_authorized'] is False)
p = solution.contact_constraints('UY', [accounts[3]], lim_materials, None)
check('没有任何记录：no_known_restriction 但仍不授权', p['channels']['sms'] == 'no_known_restriction' and p['actual_contact_authorized'] is False)

failed = [n for n, ok, _ in RESULTS if not ok]
print(f'\n{len(RESULTS) - len(failed)}/{len(RESULTS)} passed')
sys.exit(1 if failed else 0)
