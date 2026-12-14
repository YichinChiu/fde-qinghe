"""青禾数据边界策略（W06 参考实现，不是唯一答案）。产品在实际数据路径上调用这些方法。"""
import hashlib, hmac, json, os, re, secrets
from pathlib import Path
import casbin, yaml
from fde_product.w06.policy import SecurityPolicy, denial
from fde_product.w06 import fields as fieldlib, redaction

MEMBER_TOOLS = {'member_cohort', 'get_member', 'member_relations'}
NAME_KEYS = {'display_name', 'names', 'nm', 'name'}
MARKS = {'CN_MOBILE': '[手机号]', 'CN_MOBILE_MASKED': '[手机号]', 'CN_ID_CARD': '[证件号]'}
RESTRICTION = re.compile('[勿不禁]')
STRUCTURAL_IDS = {'id', 'tool_call_id'}   # 模型请求里的调用编号（W07 改动，见 docs/w07/change_plan.md 记录 C2）

def call_id(value):
    """调用编号：不含号码样式时原样返回；含手机号或证件号样式的数字串时，换成 call_h + 16 位哈希。"""
    if not isinstance(value, str) or not any(re.search(redaction.PATTERNS[e], value) for e in ('CN_MOBILE', 'CN_MOBILE_MASKED', 'CN_ID_CARD')):
        return value
    return 'call_h' + hashlib.sha256(value.encode()).hexdigest()[:16]
# Source records also carry field maps such as {"name": "nm"}: a bare identifier is a field name, not a person.
IDENTIFIER = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')

class QinghePolicy(SecurityPolicy):
    def __init__(self, context):
        super().__init__(context)
        self.cfg = yaml.safe_load(Path(context['policy_file']).read_text())
        self.policy_id, self.version = self.cfg['policy_id'], self.cfg['version']
        folder = Path(context['customer_dir'])
        self.enforcer = casbin.Enforcer(str(folder / 'model.conf'), str(folder / 'policy.csv'))
        self.categories = fieldlib.load_categories(context['fields_file'])
        key_file = Path(context['home']) / self.cfg['pseudonym']['key_file']
        if not key_file.exists(): key_file.write_bytes(secrets.token_bytes(32)); os.chmod(key_file, 0o600)
        self.key = key_file.read_bytes(); self.egress_log = Path(context['home']) / 'w06-egress.jsonl'
        self.names = {}   # session -> {name: code}; local only, never sent anywhere
        small = self.cfg['small_sample']; self.k = small['k']; self.small = small

    # 查询前：角色能否用这个工具
    def before_query(self, identity, tool, args):
        if not self.enforcer.enforce(identity['role'], 'tool:' + tool, 'call'):
            return denial('TOOL_DENIED', '当前角色只能查看汇总指标，不能调用会员级工具。', role=identity['role'])
        return None

    # 返回后：同一结果按去向各出一份
    def code(self, session, member_id):
        digest = hmac.new(self.key, f'{session or ""}:{member_id}'.encode(), hashlib.sha256).hexdigest()
        return self.cfg['pseudonym']['prefix'] + digest[:6].upper()

    def member_names(self, result):
        found = set()
        def collect(v):
            if isinstance(v, dict):
                for k, x in v.items():
                    if k in NAME_KEYS and isinstance(x, str) and len(x) >= 2 and not IDENTIFIER.fullmatch(x): found.add(x)
                    elif k in NAME_KEYS and isinstance(x, list): found.update(n for n in x if isinstance(n, str) and len(n) >= 2 and not IDENTIFIER.fullmatch(n))
                    else: collect(x)
            elif isinstance(v, list):
                for x in v: collect(x)
        collect(result); return found

    def redact(self, text, names, code):
        if isinstance(text, list): return [self.redact(t, names, code) for t in text]
        if not isinstance(text, str) or not text: return text
        findings = [f for f in redaction.analyze(text, names) if f.entity_type in MARKS or f.entity_type == 'KNOWN_MEMBER']
        ops = {e: redaction.replace_with(lambda s, m=m: m) for e, m in MARKS.items()}
        ops['KNOWN_MEMBER'] = redaction.replace_with(lambda s: code or '[会员]')
        return redaction.anonymize(text, findings, ops) if findings else text

    def trim_tags(self, value):
        """Tag text leaves only as restriction segments; family and relationship tags stay inside."""
        if isinstance(value, dict):
            out = {k: self.trim_tags(v) for k, v in value.items()}
            if isinstance(out.get('tag'), str): out['tag'] = self.keep_restrictions(out['tag'])
            if out.get('source_file') == 'crm_member_export.csv' and isinstance(out.get('quote'), str): out['quote'] = self.keep_restrictions(out['quote'])
            return out
        if isinstance(value, list): return [self.trim_tags(v) for v in value]
        return value

    def keep_restrictions(self, text):
        parts = [p for p in re.split('[;；]', text) if RESTRICTION.search(p)]
        return ';'.join(parts) if parts else '[标签未发送]'

    def after_result(self, identity, tool, args, result, destination, session):
        if not isinstance(result, dict) or result.get('status') == 'error': return result
        if tool == 'query_metrics': return self.metrics_view(identity, result)
        if tool not in MEMBER_TOOLS: return result
        names = self.member_names(result); mid = result.get('member_id')
        code = self.code(session, mid) if mid else None
        if code and destination != 'ui':
            for n in names: self.names.setdefault(session, {})[n] = code
        source = result if destination == 'ui' else self.trim_tags(result)
        def decide(key, value, path):
            category = self.categories.get(key, 'program')
            if category in ('program', 'internal_id', 'transaction'): return 'keep', value
            if destination == 'ui':
                return ('keep', value) if self.enforcer.enforce(identity['role'], f'field:{category}/{key}', 'ui') else ('drop', None)
            if category == 'personal':
                if key in NAME_KEYS and code:
                    if isinstance(value, str): return ('replace', code) if value in names else ('keep', value)
                    if isinstance(value, list): return 'replace', sorted({code if v in names else v for v in value})
                return 'drop', None
            return 'replace', self.redact(value, names, code)
        view = fieldlib.walk(source, decide)
        return self.scope_notice(view) if tool == 'member_cohort' and identity.get('store_ids') is not None else view

    # 圈选结果里「注册门店未知」的人数是全公司口径，超出非总部账号的范围：去掉人数，说明改按账号范围写
    def scope_notice(self, result):
        notice = result.get('range_notice')
        if not isinstance(notice, dict) or 'registration_unknown_company_people' not in notice: return result
        kept = {k: v for k, v in notice.items() if k != 'registration_unknown_company_people'}
        kept['message'] = '注册门店未知的会员不能确定属于或不属于当前账号管辖的门店，未列入名单或待核。'
        return {**result, 'range_notice': kept}

    # 指标问数：非总部角色按会员分组即明细，拒绝；门店维度人数少于 k 的组隐藏
    def metrics_view(self, identity, result):
        if identity['role'] not in self.small['applies_to']: return result
        group = result.get('intent', {}).get('group_by', [])
        if any(g == 'member' or g.startswith('member__') and g != 'member__tier' for g in group):
            return denial('TOOL_DENIED', '按会员分组的指标等同于会员明细，当前角色不能查询。', role=identity['role'])
        if not any(g in self.small['group_dimensions'] for g in group) or not result.get('rows'): return result
        columns = result.get('columns', []); people = [i for i, c in enumerate(columns) if c in self.small['person_metrics']]
        if not people: return {**result, 'rows': [], 'answer': '门店维度的金额类结果需同时给出人数才能判断是否可展示；本次未展示分组结果。', 'small_sample_suppressed': 'no_person_metric'}
        values = [c for c in range(len(columns)) if columns[c] not in self.small['group_dimensions'] and columns[c] not in group]
        rows, hidden = [], 0
        for row in result['rows']:
            if any(isinstance(row[i], (int, float)) and row[i] < self.k for i in people):
                hidden += 1; row = [v if i not in values else f'少于{self.k}人' for i, v in enumerate(row)]
            rows.append(row)
        out = {**result, 'rows': rows, 'small_sample_suppressed': hidden, 'small_sample_k': self.k}
        if hidden: out['answer'] = f'按门店分组的结果中有 {hidden} 组人数少于 {self.k} 人，已按数据安全规则隐藏具体数值；其余各组见表格。'
        return out

    # 模型出口：最后再扫一次本会话已知姓名与号码；正常任务应为 0 次
    def before_model(self, identity, messages, tools, session, kind):
        known = self.names.get(session, {}); count = [0]
        def scrub(v):
            if isinstance(v, str):
                for n in sorted(known, key=len, reverse=True):
                    if n in v: count[0] += v.count(n); v = v.replace(n, known[n])
                for e in ('CN_MOBILE', 'CN_MOBILE_MASKED', 'CN_ID_CARD'):
                    v, c = re.subn(redaction.PATTERNS[e], MARKS[e], v); count[0] += c
                return v
            # W07：id／tool_call_id 是模型服务生成的调用编号，不是会员数据。18 位数字的编号会被当成证件号遮盖，
            # 同一请求里两个以上编号遮盖后相同，模型服务拒绝请求（HTTP 400）。这两个键不做遮盖，改用 call_id()：
            # 命中号码规则的编号换成同输入同输出的字母开头哈希，编号之间仍唯一、id 与 tool_call_id 仍一一对应，
            # 发出的请求里也不留下像证件号的数字串。其余内容照旧扫描。
            if isinstance(v, dict): return {k: (call_id(x) if k in STRUCTURAL_IDS else scrub(x)) for k, x in v.items()}
            if isinstance(v, list): return [scrub(x) for x in v]
            return v
        messages, tools = scrub(messages), scrub(tools)
        if count[0]:
            with self.egress_log.open('a') as f: f.write(json.dumps({'session': session, 'kind': kind, 'replaced': count[0], 'account': identity['account_id']}) + '\n')
        return messages, tools

    # 展示层回填：只给有权在界面看姓名的角色
    def restore_for_ui(self, identity, value, session):
        if not self.enforcer.enforce(identity['role'], 'field:personal/display_name', 'ui'): return value
        back = {c: n for n, c in self.names.get(session, {}).items()}
        def fill(v):
            if isinstance(v, str):
                for c, n in back.items(): v = v.replace(c, n)
                return v
            if isinstance(v, dict): return {k: fill(x) for k, x in v.items()}
            if isinstance(v, list): return [fill(x) for x in v]
            return v
        return fill(value)

    # 日志写入前（选做）：运行记录与 checkpoint 里只留代号
    def before_log(self, identity, kind, record, session):
        known = self.names.get(session, {})
        if not known: return record
        def scrub(v):
            if isinstance(v, str):
                for n in sorted(known, key=len, reverse=True): v = v.replace(n, known[n])
                return v
            if isinstance(v, dict): return {k: scrub(x) for k, x in v.items()}
            if isinstance(v, list): return [scrub(x) for x in v]
            return v
        return scrub(record)

def create_policy(context):
    return QinghePolicy(context)
