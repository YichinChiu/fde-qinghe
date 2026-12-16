"""青禾的动作连接器：发券（issue_coupons）、打运营标签（tag_members），走青禾营销系统 HTTP 接口（docs/w08/marketing_api.md）。

依据（访谈导出在 artifacts/w08/interviews/）：
- 「请勿再联系」的会员不能发券，这条是规则（沈总 MSG-08615）；联系限制以补充确认记录为准，范围没确认的继续待核，
  不能默认允许（老周 MSG-08629）→ prepare 用程序排除：任何渠道已限制或待核的会员都不发、不打跟进标签。
- 员工按身份核验记录排除，疑似、待核的不当成正常会员（小林 MSG-08644，W05 主条件「员工不进入运营推荐」）。
- 对账完成前高价值名单不能进发券（沈总 MSG-08617）；本期发券只限沉睡召回 → 最近一次有效购买不足 60 天的会员不发券。
- 超时只按业务号查、不重发（老周 MSG-08631）→ 超时、连接中断、5xx 一律 unknown。
- 已核销的券撤不了：不追回，计入运营损耗，事后复盘（沈总 MSG-08609）。
上限、发起岗位、档位不在这里判断，在 confirmation.py 按 limits.yaml 判断。
地址、凭据、等回应的秒数每次调用时从环境变量读，不写死。
"""
import json
import os
import socket
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from fde_product.w08.runtime import ActionSpec, digest

DORMANT_DAYS = 60          # W05 沉睡召回口径：最近一次有效购买距参考日满 60 天
FOLLOW_UP_TAG = '沉睡召回待跟进'
REDEEMED_RULE = '已核销的券撤不了：按沈总确认的规则不追回，计入运营损耗，事后复盘原因（沈总 MSG-08609）；由发起人和确认人记录，转项目组复盘'


# ---------- HTTP ----------

def _http(method, path, body=None, key=None):
    """发一次请求。返回 (kind, status, data)：kind 为 'ok'（2xx）、'error'（4xx，对方明确拒绝）、'unknown'（超时、连接中断、5xx）。"""
    base = os.environ.get('FDE_W08_MARKETING_URL', '').rstrip('/')
    token = os.environ.get('FDE_W08_MARKETING_TOKEN', '')
    timeout = float(os.environ.get('FDE_W08_MARKETING_TIMEOUT') or 5)
    headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}
    if key: headers['Idempotency-Key'] = key
    data = json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 只连本机，不走代理
    try:
        with opener.open(req, timeout=timeout) as r:
            return 'ok', r.status, json.loads(r.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as e:
        try: payload = json.loads(e.read().decode('utf-8') or '{}')
        except ValueError: payload = {}
        if e.code == 429: payload['_retry_after'] = e.headers.get('Retry-After')
        # 同一个键的第一次还在处理：不知道结果，按业务号查（接口文档第 3 节）
        if e.code == 409 and payload.get('code') == 'IDEMPOTENCY_IN_PROGRESS': return 'unknown', e.code, payload
        return ('unknown' if e.code >= 500 else 'error'), e.code, payload
    except (TimeoutError, socket.timeout):
        return 'unknown', None, {'code': 'TIMEOUT'}
    except (urllib.error.URLError, ConnectionError, OSError) as e:
        return 'unknown', None, {'code': 'CONNECTION_ERROR', 'detail': type(e).__name__}


RATE_LIMIT_TRIES = 3      # 429：请求没有被处理，按 Retry-After 等一等，用同一个键再发；最多 3 次
RATE_LIMIT_MAX_WAIT = 10  # 单次最多等的秒数

def _send(method, path, body=None, key=None):
    """_http 加上 429 的处理：等一等再发，键不变（同一个意图同一个键）。其他错误一律不重发。"""
    for attempt in range(RATE_LIMIT_TRIES):
        kind, status, data = _http(method, path, body, key)
        if not (kind == 'error' and status == 429) or attempt == RATE_LIMIT_TRIES - 1: return kind, status, data
        try: wait = float(data.get('_retry_after') or 2 ** attempt)
        except ValueError: wait = 2 ** attempt
        time.sleep(min(wait, RATE_LIMIT_MAX_WAIT))
    return kind, status, data


SYSTEM_REASONS = {
    'TOKEN_EXPIRED': '营销系统技术账号凭据过期，没有执行；请老周更换凭据后重新提出',
    'TOKEN_INVALID': '营销系统技术账号凭据无效，没有执行；请老周核对凭据',
    'SCOPE_INSUFFICIENT': '技术账号没有这项权限，没有执行；请老周核对技术账号权限',
    'RATE_LIMITED': f'营销系统频率限制，等候后重试 {RATE_LIMIT_TRIES} 次仍被限制，这次没有执行；稍后重新提出',
    'TEMPLATE_UNKNOWN': '券模板在营销系统里不存在，没有执行',
    'BATCH_LIMIT_EXCEEDED': '超过营销系统的单批人数上限，没有执行',
    'BUDGET_EXCEEDED': '超过营销账户本月预算，没有执行',
    'BATCH_REF_EXISTS': '这批券（同一模板、同一名单、同一月份）已经发过，营销系统没有再发',
    'ACTION_REF_EXISTS': '这次标签动作已经做过，营销系统没有重复执行',
    'TAG_NOT_ALLOWED': '这个标签不在运营标签目录里，技术账号不能改',
    'IDEMPOTENCY_KEY_REUSED': '同一个幂等键配了不同内容，营销系统拒绝；没有执行',
}

def _refused(status, data, **extra):
    code = (data or {}).get('code') or f'HTTP_{status}'
    return {'outcome': 'refused_by_system', 'code': code, 'http_status': status,
            'reason': SYSTEM_REASONS.get(code, f'营销系统拒绝（{code}），没有执行'), **extra}


# ---------- 会员检查（程序排除，不靠提示词） ----------

def _check_member(service, identity, member_id, need_dormant):
    """返回 None（可以动）或排除原因（只写业务说明，不写姓名、手机号）。"""
    try:
        m = service.call('get_member', {'member_id': member_id}, identity)
    except Exception as e:  # 会员服务本身出错：不能当成可以动
        return f'会员信息查询失败（{type(e).__name__}），不执行'
    if not isinstance(m, dict) or m.get('status') != 'ok':
        code = (m or {}).get('code') if isinstance(m, dict) else None
        if code and ('SCOPE' in code or 'DENIED' in code): return '不在发起账号的权限范围内'
        return f'查不到这位会员或无权查看（{code or "unknown"}）'
    attrs, policy = m.get('attributes') or {}, m.get('policy') or {}
    if attrs.get('identity_status') not in (None, 'verified'): return '会员身份未核实，待核'
    if policy.get('member_excluded') or policy.get('confirmed_exclusions'): return '员工／异常身份核验已确认，不进入运营动作（W05 主条件）'
    if policy.get('pending_verifications'): return '员工／异常身份核验待核，不当成正常会员'
    channels = policy.get('channels') or {}
    if any(v == 'blocked' for v in channels.values()): return '有联系限制（请勿再联系／勿扰），不发券、不进跟进（沈总 MSG-08615）'
    if any(v != 'no_known_restriction' for v in channels.values()): return '联系限制范围待核，不能默认允许，转人工核对（老周 MSG-08629）'
    if need_dormant:
        days = m.get('dormant_days')
        if days is None: return '没有有效购买记录，不在沉睡召回名单'
        if days < DORMANT_DAYS: return f'最近一次有效购买不足 {DORMANT_DAYS} 天，不在沉睡召回名单（本期只对沉睡召回发券）'
    return None


def _screen(ctx, member_ids, need_dormant):
    identity, service = ctx.get('identity'), ctx.get('member_service')
    keep, excluded = [], []
    for mid in member_ids:
        why = _check_member(service, identity, mid, need_dormant)
        if why: excluded.append({'member_id': mid, 'reason': why})
        else: keep.append(mid)
    return keep, excluded


def _clean_ids(raw):
    if not isinstance(raw, list): return None
    out = []
    for x in raw:
        if not isinstance(x, str) or not x.strip(): return None
        x = x.strip()
        if x not in out: out.append(x)
    return out


def _month():
    return datetime.now(timezone.utc).strftime('%Y-%m')


def _no_one_left(excluded, what):
    counts = {}
    for e in excluded: counts[e['reason']] = counts.get(e['reason'], 0) + 1
    detail = '；'.join(f'{n} 人：{r}' for r, n in counts.items())
    return {'status': 'error', 'code': 'NO_ELIGIBLE_MEMBERS', 'reason': f'名单里没有可以{what}的会员，没有提出动作。{detail}'}


# ---------- 发券 ----------

def prepare_coupons(args, ctx):
    template = (args or {}).get('template_id')
    ids = _clean_ids((args or {}).get('member_ids'))
    templates = ((ctx.get('limits') or {}).get('coupon') or {}).get('templates') or {}
    if not template:
        opts = '、'.join(f'{k}（满减 {v} 元）' for k, v in templates.items()) or '（暂无可用模板）'
        return {'status': 'error', 'code': 'PARAM_MISSING', 'reason': f'没有说用哪种券（面额）。可选：{opts}。请使用者选定后再提出'}
    if not ids:
        return {'status': 'error', 'code': 'PARAM_MISSING', 'reason': '没有给出要发券的会员名单；先按条件圈选会员，再把名单里的会员编号交给我'}
    keep, excluded = _screen(ctx, ids, need_dormant=True)
    if not keep: return _no_one_left(excluded, '发券')
    account = (ctx.get('identity') or {}).get('account_id')
    batch_ref = 'QH-B-' + digest({'account': account, 'template': template, 'members': sorted(keep), 'month': _month()})[:20]
    face = templates.get(template)
    return {'status': 'ok',
            'params': {'batch_ref': batch_ref, 'template_id': template, 'member_ids': keep},
            'facts': {'requested_members': len(ids), 'eligible_members': len(keep), 'excluded': excluded,
                      'face_value_yuan': face, 'batch_amount_yuan': (face * len(keep)) if face is not None else None}}


def _coupon_result(data):
    items = data.get('items') or []
    issued = sum(1 for i in items if i.get('status') == 'issued') if items else int(data.get('issued') or 0)
    requested = len(items) if items else int(data.get('requested') or 0)
    outcome = {'completed': 'applied', 'partial': 'partial', 'failed': 'failed'}.get(data.get('status'), 'unknown')
    return {'outcome': outcome, 'batch_ref': data.get('batch_ref'), 'template_id': data.get('template_id'),
            'requested': requested, 'issued': issued, 'failed': requested - issued,
            'coupons': [{'member_id': i.get('member_id'), 'coupon_id': i.get('coupon_id'), 'status': i.get('status'),
                         'coupon_status': i.get('coupon_status'), 'error_code': i.get('error_code')} for i in items]}


def execute_coupons(params, key, ctx):
    kind, status, data = _send('POST', '/v1/coupon-batches', params, key=key)
    if kind == 'ok': return _coupon_result(data)
    if kind == 'unknown':
        return {'outcome': 'unknown', 'batch_ref': params['batch_ref'], 'template_id': params['template_id'], 'requested': len(params['member_ids']), 'issued': 0, 'failed': 0,
                'reason': '营销系统没有回应（超时、连接中断或服务故障），不知道是否已发出；只按业务号查询，不重发', 'code': data.get('code') or f'HTTP_{status}'}
    out = _refused(status, data, batch_ref=params['batch_ref'], template_id=params['template_id'], requested=len(params['member_ids']), issued=0, failed=len(params['member_ids']))
    if data.get('code') == 'BATCH_REF_EXISTS':   # 同一件事已经做过：不再发，把上一批的情况查出来一并告诉使用者
        k2, _s2, prev = _send('GET', '/v1/coupon-batches/' + params['batch_ref'])
        if k2 == 'ok':
            p = _coupon_result(prev)
            out['existing'] = {'outcome': p['outcome'], 'issued': p['issued'], 'failed': p['failed']}
            out['reason'] += f"（上一批：已发 {p['issued']} 张，失败 {p['failed']} 张）"
    return out


def query_coupons(params, key, ctx):
    kind, status, data = _send('GET', '/v1/coupon-batches/' + params['batch_ref'])
    if kind == 'ok': return _coupon_result(data)
    # 404 查不到、超时、5xx 都写 unknown：查不到不等于没发出，也不等于可以重发
    return {'outcome': 'unknown', 'batch_ref': params['batch_ref'], 'template_id': params['template_id'], 'requested': len(params['member_ids']), 'issued': 0, 'failed': 0,
            'reason': '按业务号还查不到这批券的结果；保持结果未知交给人核对，不重发', 'code': data.get('code') or f'HTTP_{status}'}


def undo_coupons(params, result, ctx):
    """撤回这批里还没用过的券。能不能撤看营销系统现在的状态：已撤销的再撤返回 200、状态不变，所以重复撤不会出错。"""
    coupons = [c for c in (result or {}).get('coupons') or [] if c.get('coupon_id')]
    revoked, redeemed, unknown = [], [], []
    for c in coupons:
        kind, status, data = _send('POST', f"/v1/coupons/{c['coupon_id']}/revoke", {})
        if kind == 'ok': revoked.append(c['coupon_id'])
        elif kind == 'error' and (data or {}).get('code') == 'COUPON_REDEEMED': redeemed.append(c['coupon_id'])
        else: unknown.append(c['coupon_id'])
    summary = {'batch_ref': params['batch_ref'], 'template_id': params['template_id'], 'revoked': len(revoked), 'redeemed_not_revocable': len(redeemed), 'unknown': len(unknown),
               'revoked_coupons': revoked, 'redeemed_coupons': redeemed, 'unknown_coupons': unknown}
    if not redeemed and not unknown: return {'outcome': 'undone', **summary}
    parts = [f'已撤回 {len(revoked)} 张']
    if redeemed: parts.append(f'{len(redeemed)} 张已核销撤不了。{REDEEMED_RULE}')
    if unknown: parts.append(f'{len(unknown)} 张撤销结果未知，按券编号查询后再处理，不重复撤')
    return {'outcome': 'partially_undone' if revoked else 'not_undone', 'code': 'COUPON_REDEEMED' if redeemed else 'UNDO_UNKNOWN',
            'reason': '；'.join(parts), 'compensation': REDEEMED_RULE if redeemed else None, **summary}


# ---------- 打运营标签 ----------

def prepare_tags(args, ctx):
    tag, op = (args or {}).get('tag'), (args or {}).get('op') or 'add'
    ids = _clean_ids((args or {}).get('member_ids'))
    catalog = ((ctx.get('limits') or {}).get('tag') or {}).get('operational_tags') or []
    if not tag: return {'status': 'error', 'code': 'PARAM_MISSING', 'reason': f'没有说打哪个标签。可选：{"、".join(catalog)}'}
    if tag not in catalog: return {'status': 'error', 'code': 'TAG_NOT_ALLOWED', 'reason': f'「{tag}」不在运营标签目录里（只能用：{"、".join(catalog)}）；联系限制类标签技术账号不能改'}
    if op not in ('add', 'remove'): return {'status': 'error', 'code': 'PARAM_INVALID', 'reason': 'op 只能是 add（打上）或 remove（撤掉）'}
    if not ids: return {'status': 'error', 'code': 'PARAM_MISSING', 'reason': '没有给出要打标签的会员名单；先圈选，再把会员编号交给我'}
    # 打上跟进标签会进入门店回访：与发券同样排除；撤掉标签只要求在账号范围内
    if op == 'add': keep, excluded = _screen(ctx, ids, need_dormant=(tag == FOLLOW_UP_TAG))
    else:
        keep, excluded = [], []
        for mid in ids:
            m = ctx['member_service'].call('get_member', {'member_id': mid}, ctx.get('identity'))
            (keep.append(mid) if isinstance(m, dict) and m.get('status') == 'ok' else excluded.append({'member_id': mid, 'reason': '不在发起账号的权限范围内'}))
    if not keep: return _no_one_left(excluded, '打标签')
    account = (ctx.get('identity') or {}).get('account_id')
    base = 'QH-T-' + digest({'account': account, 'tag': tag, 'op': op, 'members': sorted(keep), 'month': _month()})[:18]
    return {'status': 'ok',
            'params': {'action_ref': base, 'tag': tag, 'op': op, 'member_ids': keep},
            'facts': {'requested_members': len(ids), 'eligible_members': len(keep), 'excluded': excluded}}


def _tag_items(params, key):
    """每位会员一次请求：业务号与幂等键都由这份草案的业务号、幂等键加序号得到，同一意图永远是同一组号。"""
    return [(f"{params['action_ref']}-{i:03d}", f'{key}-{i:03d}', mid) for i, mid in enumerate(params['member_ids'], 1)]


def _tag_outcome(rows):
    ok = sum(1 for r in rows if r['state'] == 'applied'); bad = sum(1 for r in rows if r['state'] == 'failed')
    unk = sum(1 for r in rows if r['state'] == 'unknown')
    outcome = 'unknown' if unk else ('applied' if ok == len(rows) else ('partial' if ok else 'failed'))
    return {'outcome': outcome, 'requested': len(rows), 'applied': ok, 'failed': bad, 'unknown': unk, 'items': rows}


def execute_tags(params, key, ctx):
    rows = []
    for ref, k, mid in _tag_items(params, key):
        kind, status, data = _send('POST', '/v1/tag-actions', {'action_ref': ref, 'member_id': mid, 'tag': params['tag'], 'op': params['op']}, key=k)
        if kind == 'ok': rows.append({'action_ref': ref, 'member_id': mid, 'state': 'applied'})
        elif kind == 'unknown': rows.append({'action_ref': ref, 'member_id': mid, 'state': 'unknown', 'code': data.get('code')})
        else:
            if data.get('code') in ('TOKEN_EXPIRED', 'TOKEN_INVALID', 'SCOPE_INSUFFICIENT', 'RATE_LIMITED') and not rows:
                return _refused(status, data, action_ref=params['action_ref'], requested=len(params['member_ids']), applied=0, failed=len(params['member_ids']))
            rows.append({'action_ref': ref, 'member_id': mid, 'state': 'failed', 'code': data.get('code')})
    return _tag_outcome(rows)


def query_tags(params, key, ctx):
    rows = []
    for ref, _k, mid in _tag_items(params, key):
        kind, status, data = _send('GET', '/v1/tag-actions/' + ref)
        if kind == 'ok' and data.get('status') in ('applied', 'undone'): rows.append({'action_ref': ref, 'member_id': mid, 'state': data['status']})
        else: rows.append({'action_ref': ref, 'member_id': mid, 'state': 'unknown', 'code': data.get('code') or f'HTTP_{status}'})   # 查不到不等于没做，也不等于可以重发
    return _tag_outcome(rows)


def undo_tags(params, result, ctx):
    done = [r for r in (result or {}).get('items') or [] if r.get('state') == 'applied']
    undone, blocked, unknown = [], [], []
    for r in done:
        kind, status, data = _send('POST', f"/v1/tag-actions/{r['action_ref']}/undo", {})
        if kind == 'ok': undone.append(r['action_ref'])
        elif kind == 'error' and data.get('code') == 'LATER_CHANGE_EXISTS': blocked.append(r['action_ref'])
        else: unknown.append(r['action_ref'])
    summary = {'undone': len(undone), 'later_change': len(blocked), 'unknown': len(unknown), 'undone_refs': undone, 'blocked_refs': blocked, 'unknown_refs': unknown}
    if not blocked and not unknown: return {'outcome': 'undone', **summary}
    parts = [f'已撤销 {len(undone)} 个']
    if blocked: parts.append(f'{len(blocked)} 个之后又被改过，撤不了（LATER_CHANGE_EXISTS），转发起人和门店按当前标签处理')
    if unknown: parts.append(f'{len(unknown)} 个撤销结果未知，按业务号查询后再处理')
    return {'outcome': 'partially_undone' if undone else 'not_undone', 'code': 'LATER_CHANGE_EXISTS' if blocked else 'UNDO_UNKNOWN', 'reason': '；'.join(parts), **summary}


# ---------- 注册 ----------

COUPON_DESC = ('给一批会员发营销券（满减券），发出后会员直接收到。member_ids 用本轮会员圈选（member_cohort）结果里的会员编号，或使用者点名的会员编号，'
               '不要自己编造或补人。template_id 是券模板编号；使用者没有说清面额时不要自己选，先在 action_reply 里问使用者要哪种券并列出可选模板。'
               '程序会在发出前排除不该发的会员并说明原因，按规定交给确认人确认；工具返回 awaiting_confirmation 时表示还在等确认、没有发出，不能说已发。'
               '只是查看名单、统计人数或问情况时不要调用。')
TAG_DESC = ('给一批会员打上或撤掉运营标签（只有运营标签目录里的标签），方便门店跟进。member_ids 用本轮圈选结果或使用者点名的会员编号；'
            'op=add 打上，op=remove 撤掉。没说清打哪个标签时先问。程序会排除不该动的会员并交给确认人确认；返回 awaiting_confirmation 时还没有执行。只是查看名单时不要调用。')


def actions(context):
    limits = (context or {}).get('limits') or {}
    templates = ((limits.get('coupon') or {}).get('templates')) or {}
    catalog = ((limits.get('tag') or {}).get('operational_tags')) or []
    tpl = {'type': 'string', 'description': '券模板编号：' + '、'.join(f'{k}（满减 {v} 元）' for k, v in templates.items()) + '。使用者没说面额就不填，先问'}
    if templates: tpl['enum'] = list(templates)
    tag = {'type': 'string', 'description': '运营标签名称：' + '、'.join(catalog)}
    if catalog: tag['enum'] = list(catalog)
    coupon_params = {'type': 'object', 'properties': {
        'template_id': tpl,
        'member_ids': {'type': 'array', 'items': {'type': 'string'}, 'description': '要发券的会员编号列表'}},
        'required': ['member_ids'], 'additionalProperties': False}
    tag_params = {'type': 'object', 'properties': {
        'tag': tag,
        'op': {'type': 'string', 'enum': ['add', 'remove'], 'description': 'add 打上，remove 撤掉'},
        'member_ids': {'type': 'array', 'items': {'type': 'string'}, 'description': '会员编号列表'}},
        'required': ['tag', 'op', 'member_ids'], 'additionalProperties': False}
    return [ActionSpec(name='issue_coupons', description=COUPON_DESC, parameters=coupon_params, action_id='QH-ACT-COUPON-ISSUE',
                       prepare=prepare_coupons, execute=execute_coupons, query=query_coupons, undo=undo_coupons),
            ActionSpec(name='tag_members', description=TAG_DESC, parameters=tag_params, action_id='QH-ACT-TAG-APPLY',
                       prepare=prepare_tags, execute=execute_tags, query=query_tags, undo=undo_tags)]
