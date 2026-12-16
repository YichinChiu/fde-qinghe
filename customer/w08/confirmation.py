"""青禾的确认策略：每个动作放在哪一档、谁确认、确认人看到什么，以及执行后通知谁。

档位（docs/w08/acceptance_alignment.md 第四节）：
- 发券：执行前确认、逐批（沈总 MSG-08601 认可方向，正式档位待沈总批）。
- 打运营标签：执行前确认（档位待沈总批，MSG-08611）。
上限一律从 limits.yaml 取；任何一个上限是空的，就不执行，不当成没有上限。
确认人看到的（小林 MSG-08642）：人数、面额、排除了谁和原因、本批金额与本月额度；一批一确认。
执行后通知：店长事后能看到总部对本店会员做了什么（陈姐 MSG-08649），形式待相关方确认；先写进动作日志。
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from fde_product.w08.runtime import Decision

ROLE_NAMES = {'hq_member_ops': '总部会员运营', 'region_manager': '大区经理', 'store_manager': '门店店长', 'executive': '管理层'}


def _deny(reason, excluded=None):
    return Decision('deny', reason, None, {}, excluded or [])


def _missing(section, fields):
    return [f for f in fields if section.get(f) in (None, '', [], {})]


def _used_this_month_yuan(home, face_by_template):
    """按动作日志计算本月助手已发出的券面金额（元）：已执行的批次按发出张数计，撤回的扣除（王经理 MSG-08622 额度按动作算）。"""
    log = Path(home) / 'action_log.jsonl' if home else None
    if not log or not log.exists(): return 0
    month = datetime.now(timezone.utc).strftime('%Y-%m'); total = 0
    for line in log.read_text(encoding='utf-8').splitlines():
        try: row = json.loads(line)
        except ValueError: continue
        if row.get('action') != 'issue_coupons' or not str(row.get('at', '')).startswith(month): continue
        result = row.get('result') or {}
        face = face_by_template.get(result.get('template_id') or (row.get('params') or {}).get('template_id')) or 0
        if row.get('event') == 'result' and row.get('outcome') in ('applied', 'partial', 'unknown'):
            # 结果未知按全部发出计，宁可少放额度
            n = result.get('issued') if row.get('outcome') != 'unknown' else result.get('requested')
            total += face * int(n or 0)
        if row.get('event') in ('undone', 'undo_refused'):
            total -= face * int(result.get('revoked') or (result.get('undo') or {}).get('revoked') or 0)
    return max(total, 0)


def decide(proposal, context):
    limits = context.get('limits') or {}; identity = context.get('identity') or {}
    role = identity.get('role'); action = proposal.get('action'); params = proposal.get('params') or {}; facts = proposal.get('facts') or {}
    excluded = facts.get('excluded') or []
    if action == 'issue_coupons':
        c = limits.get('coupon') or {}
        miss = _missing(c, ['templates', 'max_face_value_yuan', 'batch_max_members', 'monthly_budget_yuan', 'proposer_roles', 'confirmer_role'])
        if miss: return _deny('发券的上限还没有经客户确认（' + '、'.join(miss) + '），按规定不执行', excluded)
        if role not in c['proposer_roles']:
            return _deny(f'当前账号岗位（{ROLE_NAMES.get(role, role)}）不能发起发券；可以发起的岗位：' + '、'.join(ROLE_NAMES.get(r, r) for r in c['proposer_roles']), excluded)
        template = params.get('template_id'); face = c['templates'].get(template)
        if face is None: return _deny(f'券模板 {template} 不在允许使用的模板里（' + '、'.join(f'{k} 满减 {v} 元' for k, v in c['templates'].items()) + '）', excluded)
        if face > c['max_face_value_yuan']: return _deny(f'单券面额 {face} 元超过上限 {c["max_face_value_yuan"]} 元（沈总确认）', excluded)
        n = len(params.get('member_ids') or [])
        if n > c['batch_max_members']: return _deny(f'这一批 {n} 人，超过单批上限 {c["batch_max_members"]} 人（沈总确认）；请缩小名单或分批', excluded)
        amount = face * n; used = _used_this_month_yuan(context.get('home'), c['templates'])
        if used + amount > c['monthly_budget_yuan']:
            return _deny(f'本批 {amount} 元，本月已用 {used} 元，超过助手每月发券额度 {c["monthly_budget_yuan"]} 元；超额要王经理和沈总一起批', excluded)
        diff = {'动作': '发券（执行前确认，一批一确认）', '发起岗位': ROLE_NAMES.get(role, role), '券模板': template, '面额（元）': face,
                '发券人数': n, '排除人数': len(excluded), '本批金额（元）': amount, '本月已用（元）': used,
                '本月额度（元）': c['monthly_budget_yuan'], '撤销边界': '未使用的可以撤回；已核销的不能撤，不追回，计入运营损耗并复盘'}
        return Decision('confirm_before', '发券直接触达会员、核销后撤不回，起步执行前确认、逐批确认（沈总 MSG-08601 认可方向，档位待批）',
                        c['confirmer_role'], diff, excluded)
    if action == 'tag_members':
        t = limits.get('tag') or {}
        miss = _missing(t, ['operational_tags', 'batch_max_members', 'proposer_roles'])
        if miss: return _deny('打标签的上限还没有经客户确认（' + '、'.join(miss) + '），按规定不执行', excluded)
        if role not in t['proposer_roles']:
            return _deny(f'当前账号岗位（{ROLE_NAMES.get(role, role)}）不能发起打标签；可以发起的岗位：' + '、'.join(ROLE_NAMES.get(r, r) for r in t['proposer_roles']), excluded)
        if params.get('tag') not in t['operational_tags']: return _deny(f'「{params.get("tag")}」不在运营标签目录里', excluded)
        n = len(params.get('member_ids') or [])
        if n > t['batch_max_members']: return _deny(f'这一次 {n} 人，超过打标签上限 {t["batch_max_members"]} 人；请缩小名单或分批', excluded)
        confirmer = (limits.get('coupon') or {}).get('confirmer_role')
        if not confirmer: return _deny('确认人岗位还没有经客户确认，按规定不执行', excluded)
        diff = {'动作': '打运营标签（执行前确认）', '发起岗位': ROLE_NAMES.get(role, role), '标签': params.get('tag'),
                '操作': '打上' if params.get('op') == 'add' else '撤掉', '人数': n, '排除人数': len(excluded),
                '撤销边界': '可以撤销；之后被改过的标签撤不了'}
        return Decision('confirm_before', '打运营标签会进入门店回访，起步执行前确认（档位待沈总批）', confirmer, diff, excluded)
    return _deny(f'未知动作 {action}，不执行', excluded)


def notice(draft, context):
    """执行后通知：发起人、确认人，以及相关门店店长事后能查到（陈姐 MSG-08649；具体形式待相关方确认）。"""
    return {'to': ['发起人', '确认人', '相关门店店长（事后查看）'], 'file': 'action_log.jsonl', 'channel': '动作日志（店长查看入口待门店系统接入）'}
