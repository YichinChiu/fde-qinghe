"""青禾 W05 客户规则：身份依据、会员属性、联系限制与运营核验。

框架负责读写、契约校验、冲突图和运行；这里只写客户业务判断。
规则依据（材料包 v0.32）：
- 03_身份关联与数据使用说明.md 第二、三节：只有当前有效、依据可定位的成功迁移和账户核查记录能证明账户关系；
  失败／撤销／状态不明的记录、相似姓名或手机号都不能自动合并；导出外引用保留缺失说明。
- coverage.json account_review：本批已核对两来源全部导出账户的开户／迁移留档，未列关联的来源为独立开户对象，
  未确认登记人的账户由运营核验记录列明（因此不能当作已核实的独立自然人）。
- 04_运营对象核验说明.md：员工结论经已核实身份作用于会员；异常注册只作用于记录指定的账户。
- 05_联系限制与建议说明.md：各来源限制在已核实身份下合并；明确禁止不被空白或较新记录解除；
  只有原因没有渠道的勿扰条目在补充确认前保持待核。
- W04 已核定的缺失值规则（customer/w04/solution.py MISSING，business_model.md 第 8 条）：
  ''、NULL、-、无 是缺失写法；“顾客”是姓名占位词，不是真实姓名。
"""
import re
import unicodedata

from fde_product.w05.records import current_records, verify_basis

RULE_VERSION = 'qinghe-w05-rules-20261008.1'

# W04 已核定的缺失写法；“顾客”为姓名占位词（W04 profile 识别，不作为真实姓名）。
MISSING_MARKERS = {'', 'NULL', '-', '无'}
NAME_PLACEHOLDERS = {'顾客'}
MASKED_MOBILE = re.compile(r'^1\d{2}\*{4}\d{4}$')

DND_FILE = '小林工作账_勿扰名单.csv'
CALLBACK_FILE = '小林工作账_回访名单.csv'
CRM_FILE = 'crm_member_export.csv'
POS_FILE = 'pos_member_export.csv'


def _clean(value):
    return unicodedata.normalize('NFKC', value or '').strip()


# ---------------------------------------------------------------- 身份依据

def identity_evidence(accounts, materials):
    ref = materials['reference_date']
    known = {a['source_id'] for a in accounts}
    evidence, findings = [], []
    same_nodes, touched_invalid = set(), set()

    def finding(record_id, source_file, source_row, reason, detail, source_ids=()):
        findings.append({'record_id': record_id, 'source_file': source_file, 'source_row': source_row,
                         'reason': reason, 'detail': detail, 'source_ids': sorted(source_ids),
                         'rule_version': RULE_VERSION})

    def edge(left, right, relation, record_id, source_file, source_row):
        evidence.append({'left': left, 'right': right, 'relation': relation, 'evidence_id': record_id,
                         'source_file': source_file, 'source_row': source_row, 'rule_version': RULE_VERSION})

    def accept(filename, left_key, right_key, states, relation_of):
        rows = materials[filename]
        valid, ignored = current_records(rows, ref, states=states)
        for item in ignored:
            r = rows[item['source_row'] - 1]
            ids = {r[left_key], r[right_key]}
            touched_invalid.update(ids & known)
            finding(item['record_id'], filename, item['source_row'], item['reason'],
                    f"状态 {r.get('status')}，有效期 {r.get('valid_from')}～{r.get('valid_until')}；"
                    '失败／撤销／状态不明或已被明确替代的记录不作当前合并依据，也不证明是两个人。', ids)
        for n, r in valid:
            left, right = r[left_key], r[right_key]
            missing = sorted({left, right} - known)
            if missing:
                # 导出外引用：保留历史引用和缺失范围，不凭空补账户或订单，也不形成指向不存在账户的边。
                finding(r['record_id'], filename, n, 'EXPORT_EXTERNAL_REFERENCE',
                        f"引用的 {','.join(missing)} 不在本次导出中；{r.get('summary', '')}", {left, right})
                continue
            if left == right:
                finding(r['record_id'], filename, n, 'SELF_REFERENCE', '两端是同一账户，不形成关系', {left})
                continue
            if not verify_basis(r, materials):
                touched_invalid.update({left, right})
                finding(r['record_id'], filename, n, 'BASIS_NOT_LOCATABLE',
                        f"依据 {r.get('basis_file')} 第 {r.get('basis_row')} 行／{r.get('basis_document_id')} "
                        '无法定位或不覆盖这两个账户', {left, right})
                continue
            relation = relation_of(r)
            if relation is None:
                touched_invalid.update({left, right})
                finding(r['record_id'], filename, n, 'UNKNOWN_CONCLUSION',
                        f"结论 {r.get('conclusion')} 不在已知取值内，保留未决", {left, right})
                edge(left, right, 'unresolved', r['record_id'], filename, n)
                continue
            if relation == 'same':
                same_nodes.update({left, right})
            edge(left, right, relation, r['record_id'], filename, n)

    # 当前有效的成功迁移：只证明指定的 POS 与 CRM 账户属于同一会员。
    accept('migration_records.csv', 'pos_source_id', 'crm_source_id', ('success',), lambda r: 'same')
    # 当前有效的账户核查：按记录结论确认同一人或不同人。
    accept('account_review_records.csv', 'left_source_id', 'right_source_id', ('current',),
           lambda r: {'same': 'same', 'different': 'different', 'unresolved': 'unresolved'}.get(r['conclusion']))

    # 同一核查组件内若同时存在“不是同一人”的有效结论，框架会判为 conflict；这里另记发现，供老周核查。
    parent = {}

    def root(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for e in evidence:
        if e['relation'] == 'same':
            parent[root(e['left'])] = root(e['right'])
    for e in evidence:
        if e['relation'] == 'different' and root(e['left']) == root(e['right']):
            finding(e['evidence_id'], e['source_file'], e['source_row'], 'VALID_EVIDENCE_CONFLICT',
                    '有效“不同人”结论与同组件“同一人”链条冲突，保留冲突，不按可连通路径合并', {e['left'], e['right']})

    # 独立开户：coverage 声明本批已核对两来源全部导出账户的开户／迁移留档，未列关联者为独立开户对象；
    # 前提是覆盖声明对应的文件哈希与本次数据一致。未确认登记人的账户（异常注册核验）不是已核实的独立自然人。
    review = materials['coverage'].get('account_review', {})
    manifest_sha = materials['manifest'].get('sha256', {})
    covered_files = {f for f in review.get('scope_files', [])
                     if review.get('file_sha256', {}).get(f) and review['file_sha256'][f] == manifest_sha.get(f)}
    if set(review.get('scope_files', [])) != covered_files:
        finding('coverage.json', 'coverage.json', 1, 'COVERAGE_HASH_MISMATCH',
                '开户核查覆盖声明的文件哈希与本次数据不一致，不据此认定独立开户', ())
    unconfirmed = {}
    ops, _ = current_records(materials['operational_verification.csv'], ref, states=('current',))
    for n, r in ops:
        if r['kind'] == 'abnormal_identity' and r['conclusion'] == 'confirmed' and verify_basis(r, materials):
            unconfirmed[r['source_id']] = (r['record_id'], n)
    external_refs = {sid for f in findings if f['reason'] == 'EXPORT_EXTERNAL_REFERENCE' for sid in f['source_ids']}
    singletons = []
    for a in accounts:
        sid = a['source_id']
        if sid in same_nodes:
            continue
        if a['source_file'] not in covered_files:
            continue
        if sid in unconfirmed:
            record_id, n = unconfirmed[sid]
            finding(record_id, 'operational_verification.csv', n, 'REGISTRANT_NOT_CONFIRMED',
                    '注册授权复核未能支持真实登记人：保留为未决来源财务桶，不计作已核实独立自然人', {sid})
            continue
        if sid in touched_invalid:
            finding(sid, a['source_file'], a['source_row'], 'ONLY_INVALID_OR_UNLOCATABLE_EVIDENCE',
                    '只有失效、状态不明或依据无法定位的关联记录，不能确认独立开户，保留未决', {sid})
            continue
        if sid in external_refs:
            # prepared-1 对账发现：唯一的“同一人”结论指向导出外账户，不属于 coverage 所说“未列关联的独立开户对象”。
            finding(sid, a['source_file'], a['source_row'], 'EXTERNAL_REFERENCE_ONLY',
                    '唯一的同一人结论指向导出外账户，导出内没有可核对的另一端；不列为独立开户，保留未决，向老周核实导出外账户及历史',
                    {sid})
            continue
        singletons.append(sid)
    return {'rule_version': RULE_VERSION, 'evidence': evidence,
            'verified_singletons': sorted(singletons), 'findings': findings}


# ---------------------------------------------------------------- 会员属性

def _field_values(s):
    raw = s['raw']
    if s['system'] == 'CRM':
        return [('name', 'nm', raw.get('nm')), ('masked_mobile', 'mobile', raw.get('mobile')),
                ('tier', 'lv', raw.get('lv')), ('registered_store', 'reg_shop', raw.get('reg_shop'))]
    return [('name', 'name', raw.get('name')), ('masked_mobile', 'mobile', raw.get('mobile'))]


def _status(field, value):
    v = _clean(value)
    if v.upper() in MISSING_MARKERS or v in MISSING_MARKERS:
        return 'missing', None
    if field == 'name' and v in NAME_PLACEHOLDERS:
        return 'placeholder', None
    if field == 'masked_mobile' and not MASKED_MOBILE.match(v):
        return 'invalid', None
    return 'present', v


def member_attributes(member_id, source_records):
    records = sorted(source_records, key=lambda s: s['source_id'])
    values = {'name': {}, 'masked_mobile': {}, 'tier': {}}
    sources = []
    for s in records:
        for field, column, value in _field_values(s):
            if field == 'registered_store':
                # 框架已按 W04 规则规范化门店号；POS 没有注册门店字段，保持未知，不用购买门店填。
                store = s.get('registered_store')
                sources.append({'source_id': s['source_id'], 'source_file': s['source_file'],
                                'source_row': s['source_row'], 'field': column, 'raw_value': value,
                                'status': 'present' if store else 'missing', 'value': store})
                continue
            status, clean = _status(field, value)
            sources.append({'source_id': s['source_id'], 'source_file': s['source_file'],
                            'source_row': s['source_row'], 'field': column, 'raw_value': value,
                            'status': status, 'value': clean})
            if clean is not None:
                values[field].setdefault(clean, []).append(s['source_id'])
    conflicts = []
    for field, found in values.items():
        # D 组隔离副本：脱敏手机号多值按“多个联系号码”呈现（masked_mobiles 全部保留），不记为属性冲突。
        # 依据：W04 业务模型 2.1／5.8 脱敏号码不作身份判断；一人可有多个号码。姓名、等级冲突不变。
        if field == 'masked_mobile':
            continue
        if len(found) > 1:
            conflicts.append({'field': field, 'values': list(found),
                              'source_ids': {v: ids for v, ids in found.items()},
                              'resolution': 'unresolved_no_representative_value'})
    names = list(values['name'])
    tiers = list(values['tier'])
    stores = sorted({s['registered_store'] for s in records if s.get('registered_store')})
    missing = sorted({x['field'] for x in sources if x['status'] != 'present'})
    return {
        # 多来源姓名不一致或全部缺失时不选代表值；只有唯一有效姓名才给显示名。
        'display_name': names[0] if len(names) == 1 else None,
        'names': names,
        'masked_mobiles': list(values['masked_mobile']),
        # 等级只来自 CRM；来源不一致或没有记录时为 None，原值保留在 sources。
        'tier': tiers[0] if len(tiers) == 1 else None,
        'conflicts': conflicts,
        'source_ids': [s['source_id'] for s in records],
        'registered_stores': stores,
        'sources': sources,
        'missing_fields': missing,
        'rule_version': RULE_VERSION,
    }


# ---------------------------------------------------------------- 联系限制与运营核验

def _restriction(sid, scope, source_file, source_row, quote, confirmations=()):
    return {'source_id': sid, 'scope': scope, 'source_file': source_file, 'source_row': source_row,
            'quote': quote, 'rule_version': RULE_VERSION, 'confirmation_records': list(confirmations)}


def _crm_tag_scopes(tag):
    out = []
    for seg in re.split(r'[,，;；、/]', tag or ''):
        seg = _clean(seg)
        if not seg:
            continue
        for part in seg.split():
            if '请勿再联系' in part or '不再联系' in part:
                out.append(('all', part))
            elif '勿打电话' in part:
                out.append(('telephone', part))
            elif '勿发短信' in part:
                out.append(('sms', part))
    return out


def _contact_index(materials):
    if '_w05_contact_index' in materials:
        return materials['_w05_contact_index']
    ref = materials['reference_date']
    restrictions, exclusions, problems = {}, {}, []

    def add(sid, item):
        restrictions.setdefault(sid, []).append(item)

    # 1) CRM 备注中明确写出渠道的限制（W04 归为“触达限制”）：直接按原文渠道生效。
    for n, r in enumerate(materials[CRM_FILE], 1):
        for scope, quote in _crm_tag_scopes(r.get('tag')):
            add('CRM:' + r['hy_id'], _restriction('CRM:' + r['hy_id'], scope, CRM_FILE, n, quote))

    # 2) 补充确认记录：必须指向原条目、原文和账户一致、依据可定位且当前有效，才确定渠道范围。
    dnd = materials[DND_FILE]
    confirmations = {}
    valid, ignored = current_records(materials['contact_scope_confirmation.csv'], ref, states=('current', 'pending'))
    for n, c in valid:
        info = {'record_id': c['record_id'], 'status': c['status'], 'channel_scope': c['channel_scope'],
                'confirmed_at': c['confirmed_at'], 'basis_file': c['basis_file'], 'basis_row': c['basis_row'],
                'basis_document_id': c['basis_document_id'], 'summary': c['summary'],
                'source_file': 'contact_scope_confirmation.csv', 'source_row': n}
        try:
            original = dnd[int(c['original_row']) - 1] if c['original_file'] == DND_FILE else None
        except (ValueError, IndexError):
            original = None
        ok = (original is not None and 'CRM:' + original['会员号'] == c['source_id']
              and _clean(original['原因']) == _clean(c['original_quote']) and verify_basis(c, materials))
        info['accepted'] = bool(ok and c['status'] == 'current' and c['channel_scope'] in ('all', 'telephone', 'sms'))
        if not ok:
            problems.append({'record_id': c['record_id'], 'reason': 'CONFIRMATION_NOT_MATCHING_ORIGINAL_OR_BASIS'})
        confirmations.setdefault((c['original_file'], c['original_row']), []).append(info)
    for item in ignored:
        problems.append(item)

    # 3) 小林勿扰工作账：原因本身不说明渠道；有被采信的补充确认才确定范围，否则待核。
    for n, r in enumerate(dnd, 1):
        sid = 'CRM:' + r['会员号']
        found = confirmations.get((DND_FILE, str(n)), [])
        scopes = sorted({c['channel_scope'] for c in found if c['accepted']})
        quote = f"{r['原因']}（登记日期 {r['登记日期']}）"
        if scopes:
            for scope in scopes:
                add(sid, _restriction(sid, scope, DND_FILE, n, quote, found))
        else:
            add(sid, _restriction(sid, 'unknown', DND_FILE, n, quote, found))

    # 4) 回访工作账中明确“要求不再联系”：属于明确请勿再联系，限制全部渠道。
    for n, r in enumerate(materials[CALLBACK_FILE], 1):
        if '要求不再联系' in _clean(r.get('回访结果')):
            sid = 'CRM:' + r['会员号']
            note = _clean(r.get('备注'))
            add(sid, _restriction(sid, 'all', CALLBACK_FILE, n,
                                  f"回访结果“{r['回访结果']}”（回访日期 {r['回访日期']}）" + (f"：{note}" if note else '')))

    # 5) 员工／异常核验：只有当前有效、已确认且依据可定位的记录才排除；其余保留待核。
    valid, ignored = current_records(materials['operational_verification.csv'], ref, states=('current',))
    for n, r in valid:
        confirmed = r['conclusion'] == 'confirmed' and verify_basis(r, materials)
        exclusions.setdefault(r['source_id'], []).append({
            'source_id': r['source_id'], 'kind': r['kind'],
            'verification': 'confirmed' if confirmed else 'unknown',
            'scope': r['scope'], 'source_file': 'operational_verification.csv', 'source_row': n,
            'quote': r['summary'], 'record_id': r['record_id'], 'basis_file': r['basis_file'],
            'basis_row': r['basis_row'], 'basis_document_id': r['basis_document_id'],
            'confirmed_at': r['confirmed_at'], 'rule_version': RULE_VERSION})
    rows = materials['operational_verification.csv']
    for item in ignored:
        r = rows[item['source_row'] - 1]
        exclusions.setdefault(r['source_id'], []).append({
            'source_id': r['source_id'], 'kind': r['kind'], 'verification': 'unknown', 'scope': r['scope'],
            'source_file': 'operational_verification.csv', 'source_row': item['source_row'],
            'quote': f"{r['summary']}（{item['reason']}）", 'record_id': r['record_id'], 'rule_version': RULE_VERSION})

    cov = materials['coverage'].get('operational_verification', {})
    manifest_sha = materials['manifest'].get('sha256', {})
    covered = {f for f in cov.get('scope_files', [])
               if cov.get('file_sha256', {}).get(f) and cov['file_sha256'][f] == manifest_sha.get(f)}
    topics = set(cov.get('checked_topics', []))
    index = {'restrictions': restrictions, 'exclusions': exclusions, 'problems': problems,
             'covered_files': covered, 'topics_complete': {'employee', 'abnormal_identity'} <= topics}
    materials['_w05_contact_index'] = index
    return index


def contact_constraints(member_id, source_records, materials, channel):
    idx = _contact_index(materials)
    ids = sorted(s['source_id'] for s in source_records)
    evidence = [e for sid in ids for e in idx['restrictions'].get(sid, [])]
    scopes = {e['scope'] for e in evidence}
    # 合并各来源限制：明确禁止优先保留；只有不明范围时为待核；“未发现限制”不是授权。
    channels = {c: 'blocked' if ('all' in scopes or c in scopes) else 'unknown' if 'unknown' in scopes
                else 'no_known_restriction' for c in ('telephone', 'sms')}
    found = [x for sid in ids for x in idx['exclusions'].get(sid, [])]
    confirmed = [x for x in found if x['verification'] == 'confirmed']
    pending = [x for x in found if x['verification'] != 'confirmed']
    # 员工结论经已核实身份作用于会员；异常注册只排除记录指定的账户，不扩大为会员结论。
    member_excluded = any(x['scope'] == 'member' for x in confirmed)
    account_exclusions = sorted({x['source_id'] for x in confirmed if x['scope'] == 'account'})
    coverage_complete = (idx['topics_complete'] and not pending
                         and all(s['source_file'] in idx['covered_files'] for s in source_records))
    return {
        'member_id': member_id,
        'status': 'unknown' if pending or 'unknown' in channels.values() else 'ok',
        'channels': channels,
        'restriction_evidence': evidence,
        'member_excluded': member_excluded,
        'account_exclusions': account_exclusions,
        'all_source_accounts_excluded': bool(ids) and set(account_exclusions) == set(ids),
        'confirmed_exclusions': confirmed,
        'pending_verifications': pending,
        'verification_coverage_complete': coverage_complete,
        'actual_contact_authorized': False,
        'requested_channel': channel,
        'rule_version': RULE_VERSION,
    }
