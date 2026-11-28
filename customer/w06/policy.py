"""Customer security policy for 青禾 member data (qinghe-member-boundary). The product calls these mount points on the
actual data path (docs/w06/README.md); the rules come from security_policy.yaml, fields.linkml.yaml and Casbin.

  before_query    role x tool (Casbin); executives get TOOL_DENIED for member-level tools
  after_result    one view per destination: 'model' / 'log' (names -> stable codes, other personal fields dropped,
                  free text recognised and replaced, family tags removed), 'ui' (Casbin field rules per role);
                  query_metrics: small-sample suppression and member-grain refusal for non-HQ roles
  before_model    last check on every outgoing request: known names of this session and number patterns;
                  metric explanation requests get the same small-sample suppression
  restore_for_ui  codes -> names for roles allowed to see names, display only, never written back
  before_log      run records and metric traces scrubbed the same way; metric traces suppressed for non-HQ
"""
import hashlib, hmac, json, re, secrets
from datetime import datetime, timezone
from pathlib import Path
import casbin, yaml
from fde_product.w06.fields import load_categories, walk
from fde_product.w06.policy import SecurityPolicy, denial
from fde_product.w06.redaction import PATTERNS, analyze, anonymize, replace_with

DESTINATIONS = ('ui', 'model', 'log')
NAME_KEYS = ('display_name', 'names', 'nm', 'name')
FIELD_WORDS = {'nm', 'name', 'display_name', 'names', 'mobile', 'birth', 'reg_dev', 'tag', 'member_id', 'phone', 'masked_mobile'}
CONFLICT_FIELD = {'masked_mobile': 'masked_mobile', 'name': 'name', 'nm': 'nm', 'mobile': 'mobile', 'birth': 'birth'}
PERSON_COUNT_METRICS = {'buyer_count', 'refund_buyer_count', 'new_member_count', 'first_buyer_count', 'monthly_buyer_count',
                        'monthly_repeat_buyer_count', 'monthly_paid_buyer_count', 'monthly_paid_repeat_buyer_count'}
TAG_SPLIT = re.compile(r'[,，;；、/]')
TAG_KEEP = re.compile(r'勿|不再联系|电话|短信|打不通|没接|下班后|^服务-')
NUMBER_RX = [(re.compile(PATTERNS['CN_MOBILE']), '[手机号]'), (re.compile(PATTERNS['CN_MOBILE_MASKED']), '[手机号]'),
             (re.compile(PATTERNS['CN_ID_CARD']), '[证件号]')]
MAYBE_NUMBER = re.compile(r'\d{7}|\*{4}')
ROLE_NAMES = {'hq_member_ops': '总部会员运营', 'region_manager': '大区经理', 'store_manager': '门店店长', 'executive': '管理层'}

class CustomerPolicy(SecurityPolicy):
    policy_id = 'qinghe-member-boundary'
    version = '0.2'

    def __init__(self, context):
        super().__init__(context)
        customer = Path(context['customer_dir'])
        self.rules = yaml.safe_load(Path(context['policy_file']).read_text(encoding='utf-8'))
        if self.rules.get('policy_id') != self.policy_id or str(self.rules.get('version')) != self.version:
            raise ValueError('W06_POLICY_VERSION_MISMATCH')
        self.enforcer = casbin.Enforcer(str(customer / 'model.conf'), str(customer / 'policy.csv'))
        self.categories = load_categories(context['fields_file'])
        self.treatment = self.rules['field_treatment']; self.overrides = self.rules.get('field_overrides', {})
        small = self.rules['small_sample']; self.k = int(small['k']); self.small_roles = set(small['roles'])
        self.home = Path(context['home']); self.project = context.get('project')
        self.key = self.load_key(self.home / 'w06-pseudonym.key')
        self.codebook = {}         # code -> display name, process memory only, for restore_for_ui
        self.session_names = {}    # session -> {known name: code or '[姓名]'}
        self.headcounts = {}       # cached buyer_count companions for small-sample checks

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def load_key(path):
        if not path.exists():
            path.write_bytes(secrets.token_bytes(32))
        return path.read_bytes()

    def code(self, member_id):
        return '会员' + hmac.new(self.key, member_id.encode(), hashlib.sha256).hexdigest()[:6].upper()

    def allowed(self, identity, obj, act):
        return bool(identity) and self.enforcer.enforce(identity['role'], obj, act)

    def treat(self, key, category, destination):
        return self.overrides.get(key, {}).get(destination) or self.treatment[category][destination]

    def known_names(self, result):
        """Names of the member in this result (attributes, source rows, account rows, name conflicts); field names excluded."""
        names = set(); attrs = result.get('attributes') or {}
        names.add(attrs.get('display_name')); names.update(attrs.get('names') or [])
        for s in attrs.get('sources') or []:
            if s.get('field') in NAME_KEYS: names.update([s.get('value'), s.get('raw_value')])
        for c in attrs.get('conflicts') or []:
            if c.get('field') in NAME_KEYS: names.update(c.get('values') or [])
        for a in result.get('accounts') or []:
            raw = a.get('raw') or {}; names.update([raw.get('nm'), raw.get('name')])
        return {n.strip() for n in names if isinstance(n, str) and len(n.strip()) >= 2 and n.strip().lower() not in FIELD_WORDS}

    def remember(self, session, name_map, display):
        self.session_names.setdefault(session, {}).update(name_map)
        for code, name in display.items(): self.codebook[code] = name

    def scrub_text(self, text, name_map):
        """Plain replacement of known names (longest first) and number patterns; used where Presidio is not needed."""
        hits = 0
        for n in sorted(name_map, key=len, reverse=True):
            if n in text: hits += text.count(n); text = text.replace(n, name_map[n])
        for rx, rep in NUMBER_RX:
            text, n = rx.subn(rep, text); hits += n
        return text, hits

    def redact(self, text, name_map, key=None):
        """Free text: family/profile tag segments removed, then Presidio known-name and number recognisers."""
        if not isinstance(text, str) or not text:
            return text
        if key == 'tag':
            text = '，'.join(seg for seg in (s.strip() for s in TAG_SPLIT.split(text)) if seg and TAG_KEEP.search(seg))
            if not text: return ''
        if not any(n in text for n in name_map) and not MAYBE_NUMBER.search(text):
            return text
        findings = analyze(text, list(name_map), entities=['KNOWN_MEMBER', 'CN_MOBILE', 'CN_MOBILE_MASKED', 'CN_ID_CARD'])
        if not findings: return text
        ops = {'KNOWN_MEMBER': replace_with(lambda t: name_map.get(t, '[姓名]')),
               'CN_MOBILE': replace_with(lambda t: '[手机号]'), 'CN_MOBILE_MASKED': replace_with(lambda t: '[手机号]'),
               'CN_ID_CARD': replace_with(lambda t: '[证件号]')}
        return anonymize(text, findings, ops)

    # ------------------------------------------------------------------ query time
    def before_query(self, identity, tool, args):
        if not self.allowed(identity, 'tool:' + tool, 'call'):
            role = ROLE_NAMES.get(identity.get('role'), identity.get('role'))
            return denial('TOOL_DENIED', f'{role}账号不能使用 {tool}：按现有系统权限，管理层看报表、不看会员明细。',
                          allowed_scope='可用：指标问数（全公司汇总，组内少于5人显示「少于5人」）、规则知识检索；'
                                        '会员名单、详情和关联记录请由总部会员运营、大区经理或店长在各自范围内查询。')
        return None

    # ------------------------------------------------------------------ after result
    def after_result(self, identity, tool, args, result, destination, session):
        if not isinstance(result, dict) or result.get('status') == 'error':
            return result
        if tool == 'query_metrics':
            return self.metric_view(identity, result, destination)
        if destination == 'ui':
            return self.ui_view(identity, result)
        return self.model_view(result, destination, session)

    def model_view(self, result, destination, session):
        mid = result.get('member_id') if isinstance(result.get('member_id'), str) else None
        names = self.known_names(result)
        code = self.code(mid) if mid else None
        name_map = {n: code or '[姓名]' for n in names}
        if code:
            display = (result.get('attributes') or {}).get('display_name') or next(iter(sorted(names)), None)
            self.remember(session, name_map, {code: display} if display else {})
        else:
            self.remember(session, name_map, {})

        def value_by_field(entry):
            field = entry.get('field'); cat = self.categories.get(field, 'program')
            if cat == 'program' or cat == 'internal_id':
                return entry
            t = self.treat(field, cat, destination)
            out = {k: v for k, v in entry.items() if k not in ('raw_value', 'value')}
            if t == 'code': out.update(raw_value=code or '[姓名]', value=code or '[姓名]')
            elif t == 'redact': out.update(raw_value=self.redact(entry.get('raw_value'), name_map, field), value=self.redact(entry.get('value'), name_map, field))
            elif t == 'keep': out.update(raw_value=entry.get('raw_value'), value=entry.get('value'))
            else: out['value_withheld'] = f'{cat}:{t}'
            return out

        def conflict(entry):
            field = CONFLICT_FIELD.get(entry.get('field'))
            if not field or self.categories.get(field) != 'personal':
                return entry
            labels = {v: (code if field in NAME_KEYS and code else f'[已隐藏的{entry["field"]}-{i + 1}]') for i, v in enumerate(entry.get('values') or [])}
            if field in NAME_KEYS and code:
                labels = {v: f'{code}（写法{i + 1}）' for i, v in enumerate(entry.get('values') or [])}
            out = dict(entry); out['values'] = [labels[v] for v in entry.get('values') or []]
            if isinstance(entry.get('source_ids'), dict):
                out['source_ids'] = {labels.get(k, '[已隐藏]'): v for k, v in entry['source_ids'].items()}
            return out

        def decide(key, value, path):
            if key == 'sources' and isinstance(value, list) and all(isinstance(e, dict) and 'field' in e for e in value):
                return ('replace', [value_by_field(e) for e in value])
            if key == 'conflicts' and isinstance(value, list):
                return ('replace', [conflict(e) if isinstance(e, dict) else e for e in value])
            cat = self.categories.get(key, 'program')
            t = self.treat(key, cat, destination)
            if t == 'drop':
                return ('drop', None)
            if t == 'code':
                if isinstance(value, list):
                    return ('replace', sorted({name_map.get(v, code or '[姓名]') for v in value if isinstance(v, str)}))
                return ('replace', name_map.get(value, code or '[姓名]') if isinstance(value, str) else value)
            if t == 'redact':
                return ('replace', self.redact_any(value, name_map, key))
            return ('keep', value)
        return walk(result, decide)

    def redact_any(self, value, name_map, key):
        if isinstance(value, str): return self.redact(value, name_map, key)
        if isinstance(value, list): return [self.redact_any(v, name_map, key) for v in value]
        if isinstance(value, dict): return {k: self.redact_any(v, name_map, key) for k, v in value.items()}
        return value

    def ui_view(self, identity, result):
        def visible(key):
            cat = self.categories.get(key)
            return cat is None or self.allowed(identity, f'field:{cat}/{key}', 'ui')

        def decide(key, value, path):
            if key == 'sources' and isinstance(value, list) and all(isinstance(e, dict) and 'field' in e for e in value):
                return ('replace', [e if visible(e.get('field')) else {k: v for k, v in e.items() if k not in ('raw_value', 'value')} | {'value_withheld': 'ui'} for e in value])
            if key == 'conflicts' and isinstance(value, list):
                out = []
                for e in value:
                    f = CONFLICT_FIELD.get(e.get('field')) if isinstance(e, dict) else None
                    if f and not visible(f):
                        labels = {v: f'[不显示-{i + 1}]' for i, v in enumerate(e.get('values') or [])}
                        e = {**e, 'values': list(labels.values()), 'source_ids': {labels.get(k, '[不显示]'): v for k, v in (e.get('source_ids') or {}).items()}}
                    out.append(e)
                return ('replace', out)
            return ('keep', value) if visible(key) else ('drop', None)
        return walk(result, decide)

    # ------------------------------------------------------------------ small samples
    def member_grain(self, intent):
        return 'member' in (intent.get('group_by') or []) or any(isinstance(f, dict) and f.get('field') == 'member' for f in intent.get('filters') or [])

    def headcount(self, intent):
        """buyer_count for the same grouping, window and filters: the number of people behind each row."""
        ask = {'metrics': ['buyer_count'], 'group_by': list(intent.get('group_by') or []), 'start': intent.get('start'), 'end': intent.get('end'), 'filters': list(intent.get('filters') or [])}
        key = json.dumps(ask, sort_keys=True, ensure_ascii=False)
        if key not in self.headcounts:
            try:
                from fde_product.metrics.engine import query_worker
                res = query_worker(self.project, ask)
            except Exception:
                res = None
            table = None
            if isinstance(res, dict) and res.get('status') in ('ok', 'partial') and 'buyer_count' in (res.get('columns') or []):
                cols = res['columns']; i = cols.index('buyer_count')
                table = {tuple(r[j] for j in range(len(cols)) if j != i): r[i] for r in res['rows']}
            self.headcounts[key] = table
        return self.headcounts[key]

    def suppress(self, result):
        """Rows of a metric result with fewer than k people show 「少于k人」 for every metric value. Returns (result, n)."""
        intent = result.get('intent') or {}; cols = result.get('columns'); rows = result.get('rows')
        if not isinstance(cols, list) or not isinstance(rows, list) or not rows:
            return result, 0
        metrics = [m for m in intent.get('metrics') or [] if m in cols]
        mi = [cols.index(m) for m in metrics]; gi = [j for j in range(len(cols)) if j not in mi]
        own = [cols.index(m) for m in metrics if m in PERSON_COUNT_METRICS]
        table = None if own else self.headcount(intent)
        label = f'少于{self.k}人'; out_rows = []; n = 0
        for r in rows:
            if own:
                people = min((r[j] for j in own if isinstance(r[j], (int, float))), default=None)
            else:
                people = None if table is None else table.get(tuple(r[j] for j in gi), 0)
            if people is None or (isinstance(people, (int, float)) and people < self.k and people != 0) or (people == 0 and not own):
                r = [label if j in mi else v for j, v in enumerate(r)]; n += 1
            out_rows.append(r)
        return {**result, 'rows': out_rows}, n

    def metric_view(self, identity, result, destination):
        if identity.get('role') not in self.small_roles:
            return result
        intent = result.get('intent') or {}
        if self.member_grain(intent):
            return denial('MEMBER_GRAIN_DENIED', '按会员分组或筛选的指标问数等同会员明细，当前角色只能看汇总，未返回结果。',
                          allowed_scope='按门店、大区、渠道、月份等维度的汇总；组内少于5人的显示「少于5人」。',
                          question=result.get('question'), intent=intent, trace_id=result.get('trace_id'), evidence_id=result.get('evidence_id'))
        out, n = self.suppress(result)
        out['small_sample_notice'] = {'k': self.k, 'suppressed_rows': n,
                                      'rule': f'非总部角色：组内人数少于 {self.k} 人的分组只显示「少于{self.k}人」；人数类指标按本行人数，其他指标按同一分组的购买人数判断。'}
        if n and isinstance(out.get('answer'), str):
            out['answer'] = out['answer'] + f'（安全策略：{n} 个分组人数少于 {self.k} 人，已显示为「少于{self.k}人」，不提供这些组的数值。）'
        return out

    # ------------------------------------------------------------------ egress
    def metrics_account_note(self, identity):
        """Tuning round 1 (2026-11-28, evidence artifacts/w06/evidence/tuning/): the product adds the account note to
        Agent requests only, so the metric agent did not know what 「本店」 meant and asked back (N1). Same facts as the
        product note, phrased as filters the metric agent can use. Scope is not enforced here: metrics stay company-wide
        by design and small groups are suppressed in after_result / before_model."""
        stores = identity.get('store_ids'); who = identity.get('role_name') or identity.get('role')
        if stores is None:
            return None
        if identity.get('scope_level') == 'region':
            return (f"【当前账号】{who}。用户说「本大区」「我们大区」时，指 {identity.get('region')} 大区：按成交地区筛选 "
                    f"store__region eq {identity.get('region')}；未说本大区时按用户原话查询，不自行加筛选，也不要为此要求澄清。")
        codes = '、'.join(stores)
        return (f"【当前账号】{who}。用户说「本店」「我们店」时，指门店编号 {codes}：默认按成交门店筛选 store "
                f"{'eq ' + stores[0] if len(stores) == 1 else 'in ' + json.dumps(stores)}；用户明确说按注册门店时用 home_store。"
                f"未说本店时按用户原话查询，不自行加筛选，也不要为此要求澄清。")

    def before_model(self, identity, messages, tools, session, kind):
        name_map = self.session_names.get(session, {}); hits = {}
        if kind == 'metrics' and len(messages) > 1 and isinstance(messages[1].get('content'), str):
            try: payload = json.loads(messages[1]['content'])
            except ValueError: payload = None
            note = self.metrics_account_note(identity) if isinstance(payload, dict) and 'catalog' in payload else None
            if note and messages[0].get('role') == 'system' and isinstance(messages[0].get('content'), str):
                messages[0]['content'] += '\n' + note
            if isinstance(payload, dict) and isinstance(payload.get('result'), dict) and identity.get('role') in self.small_roles:
                res = payload['result']
                if self.member_grain(res.get('intent') or {}):
                    payload['result'] = {**{k: v for k, v in res.items() if k not in ('rows',)}, 'rows': [], 'member_grain_denied': True}
                else:
                    payload['result'], n = self.suppress(res)
                    payload['result']['small_sample_notice'] = {'k': self.k, 'suppressed_rows': n}
                messages[1]['content'] = json.dumps(payload, ensure_ascii=False)
        for m in messages:
            if isinstance(m.get('content'), str):
                m['content'], h = self.scrub_text(m['content'], name_map)
                if h: hits[m.get('role', '?')] = hits.get(m.get('role', '?'), 0) + h
            for c in m.get('tool_calls') or []:
                fn = c.get('function') or {}
                if isinstance(fn.get('arguments'), str):
                    fn['arguments'], h = self.scrub_text(fn['arguments'], name_map)
                    if h: hits['tool_call'] = hits.get('tool_call', 0) + h
        if hits:
            self.alert(identity, session, kind, hits)
        return messages, tools

    def alert(self, identity, session, kind, hits):
        line = {'at': datetime.now(timezone.utc).isoformat(), 'account_id': identity.get('account_id'), 'session': session,
                'kind': kind, 'hits_by_part': hits, 'policy': f'{self.policy_id}@{self.version}'}
        with (self.home / 'w06-egress-alerts.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(line, ensure_ascii=False) + '\n')

    def restore_for_ui(self, identity, value, session):
        if not self.allowed(identity, 'field:personal/display_name', 'ui') or not self.codebook:
            return value
        rx = re.compile('|'.join(re.escape(c) for c in sorted(self.codebook, key=len, reverse=True)))
        def fix(v):
            if isinstance(v, str): return rx.sub(lambda m: self.codebook[m.group(0)], v)
            if isinstance(v, list): return [fix(x) for x in v]
            if isinstance(v, dict): return {k: fix(x) for k, x in v.items()}
            return v
        return fix(value)

    # ------------------------------------------------------------------ logs
    def before_log(self, identity, kind, record, session):
        if kind == 'checkpoint':
            return record          # graph state already holds model views only (codes, no dropped fields)
        name_map = self.session_names.get(session, {})
        if kind == 'metric_trace' and isinstance(record, dict) and identity and identity.get('role') in self.small_roles:
            if self.member_grain(record.get('intent') or {}) and 'rows' in record:
                record = {**record, 'rows': [], 'member_grain_denied': True}
            elif 'rows' in record:
                record, _ = self.suppress(record)
            if isinstance(record.get('messages'), list):
                record = {**record, 'messages': self.before_model(identity, json.loads(json.dumps(record['messages'])), [], session, 'metrics')[0]}
        def fix(v):
            if isinstance(v, str): return self.scrub_text(v, name_map)[0]
            if isinstance(v, list): return [fix(x) for x in v]
            if isinstance(v, dict): return {k: fix(x) for k, x in v.items()}
            return v
        return fix(record)

def create_policy(context):
    return CustomerPolicy(context)
