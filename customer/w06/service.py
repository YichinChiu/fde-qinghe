"""Customer row scope inside the shared member service: member_cohort, get_member and member_relations.

identity carries account_id, role, scope_level, region and store_ids (None means the whole company), resolved by
the product from the account table. Filter in the query; never widen or silently narrow what the user asked for.

Design (docs/w06/data_security_plan.md section 4; security_policy.yaml row_scope):
- cohort: any requested store outside the account -> SCOPE_DENIED with the allowed scope; no store -> the account's
  stores are injected with scope=, never through request fields. The aggregate cache stays company-wide and is
  filtered after it is read (W05 service), so results do not depend on who asked first.
- detail / relations: allowed only when the member's registration stores meet the account's stores. Out of scope,
  registration unknown and "no such member" all get the same SCOPE_DENIED for non-HQ accounts, so existence leaks nowhere.
- relations: orders at stores outside the account are not shown; the count of hidden orders is stated.
- cohort / detail: amounts and the last purchase that include orders outside the account become "condition met" text
  (老周 MSG-06841 / MSG-06843: no cross-store orders, amounts, last purchase or totals that include them).
"""
from copy import deepcopy
from fde_product.w06.service import ScopedService
from fde_product.w06.policy import denial

K = 5   # small-sample threshold, same as security_policy.yaml small_sample.k

def scope_text(identity):
    stores = identity.get('store_ids') or []
    if identity.get('scope_level') == 'region':
        return f"{identity.get('region')}大区 {len(stores)} 家门店（按 W04 清洗后门店表）"
    return '门店 ' + '、'.join(stores)

def small(n):
    return n if n is None or n >= K or n == 0 else f'少于{K}人'

class CustomerScopedService(ScopedService):
    def scoped_cohort(self, args, identity):
        allowed = identity['store_ids']
        if allowed is None:
            return self.cohort(args)
        asked = list(args.get('store_ids') or ([args['store_id']] if args.get('store_id') else []))
        # A store that does not exist is a wrong question, not a scope breach: let W05 answer STORE_NOT_FOUND.
        missing = [s for s in asked if s not in self.existing_stores()]
        if missing:
            return self.cohort(args, scope=allowed)
        outside = sorted(set(asked) - set(allowed))
        if outside:
            return denial('SCOPE_DENIED', f'请求的门店 {"、".join(outside)} 不在当前账号的管辖范围内，未执行圈选（不会只按其中可查的门店缩小查询）。',
                          allowed_scope=scope_text(identity), requested_out_of_scope=outside, member_ids=[])
        result = self.cohort(args, scope=allowed)
        if result.get('status') in ('ok', 'partial', 'unknown', 'conflict'):
            result = {**result, 'account_scope_notice': self.unknown_registration_notice(args, identity)}
            result = self.hide_cross_scope_figures(result, args, identity)
        return result

    # 老周 MSG-06841 / MSG-06843 (2026-11-28): store managers and region managers do not see other stores' (regions')
    # orders, amounts, most recent purchase, nor totals that include them. Eligibility stays company-wide (the W05
    # rule); the figures that include orders outside the account are replaced by the condition they meet.
    CROSS = '不显示：含本账号管辖范围外门店的消费（按现有系统权限不展示）；资格按全公司口径判断'

    def orders_outside(self, member_ids, allowed, start=None, end=None):
        import duckdb
        if not member_ids: return set()
        con = duckdb.connect(str(self.project / 'data.duckdb'), read_only=True)
        try:
            q = ("select distinct member_id from raw_orders where member_id in (select unnest(?)) and status='paid' "
                 "and store_id not in (select unnest(?))" + (" and ordered_at >= ? and ordered_at < ?" if start else ''))
            return {r[0] for r in con.execute(q, [list(member_ids), list(allowed)] + ([start, end] if start else [])).fetchall()}
        finally: con.close()

    def last_purchase_store(self, member_id, ref):
        import duckdb
        con = duckdb.connect(str(self.project / 'data.duckdb'), read_only=True)
        try:
            row = con.execute("select store_id from raw_orders where member_id=? and ordered_at<? and status='paid' and paid_cents>refund_cents "
                              "order by ordered_at desc, order_id desc limit 1", [member_id, ref]).fetchone()
            return row[0] if row else None
        finally: con.close()

    def hide_cross_scope_figures(self, result, args, identity):
        members = result.get('members') or []
        if not members: return result
        allowed = set(identity['store_ids']); ref = args.get('reference_date') or self.dataset['reference_date']
        window = self.orders_outside([m['member_id'] for m in members], allowed, args.get('start'), args.get('end'))
        out, hidden = [], 0
        for m in members:
            m = dict(m)
            if m['member_id'] in window and isinstance(m.get('metric_values'), dict):
                conds = {f['metric']: f for f in args.get('metric_filters') or []}
                m['metric_values'] = {k: (f"满足 {k} {conds[k]['op']} {conds[k]['value']}（{self.CROSS}）" if k in conds else self.CROSS) for k in m['metric_values']}
                hidden += 1
            store = self.last_purchase_store(m['member_id'], ref) if m.get('last_effective_purchase') else None
            if store is not None and store not in allowed:
                days = args.get('dormant_days')
                m['last_effective_purchase'] = self.CROSS
                m['dormant_days'] = f'满足距最近有效购买 ≥{days} 天' if days else self.CROSS
            out.append(m)
        return {**result, 'members': out, 'cross_scope_figures': {
            'members_with_hidden_amounts': hidden, 'rule': '金额或最近购买含本账号范围外门店消费的，只给是否满足条件，不给数值（老周 MSG-06841、MSG-06843 确认的现有权限）。'}}

    def unknown_registration_notice(self, args, identity):
        """Members whose registration store is unknown are outside every non-HQ scope. Say so, with how many of them
        meet this request company-wide (small counts suppressed), instead of letting an empty list mean "nobody"."""
        company_args = {k: v for k, v in args.items() if k not in ('store_id', 'store_ids')}
        company = self.cohort({**company_args, 'store_id': None})
        ids = set(company.get('member_ids', [])) | set(company.get('unknown_members', [])) | set(company.get('blocked_members', []))
        n = sum(1 for m in ids if not self.members[m]['registered_stores']) if company.get('status') in ('ok', 'partial', 'unknown', 'conflict') else None
        return {'account_scope': scope_text(identity),
                'registration_unknown_matching_company': small(n),
                'message': '本账号只能看到注册门店在管辖范围内的会员；注册门店未知的会员不在任何门店或大区范围内，'
                           '明细只有总部会员运营可查。名单为空或较少不代表这类会员中没有符合条件的人，需要时请转总部会员运营核查。'}

    def in_scope(self, member_id, identity):
        allowed = identity['store_ids']
        if allowed is None:
            return True
        stores = self.registered_stores(member_id)   # None: no such member; []: registration unknown
        return bool(stores) and bool(set(stores) & set(allowed))

    def member_denial(self, identity):
        return denial('SCOPE_DENIED', '目标会员不在当前账号可查看的范围内，或无法确认其注册门店属于本范围；不提供该会员的任何信息。'
                      '注册门店未知的会员只有总部会员运营可查。', allowed_scope=scope_text(identity))

    def scoped_detail(self, args, identity):
        if not self.in_scope(args.get('member_id'), identity):
            return self.member_denial(identity)
        result = self.detail(args)
        if identity['store_ids'] is None or result.get('status') not in ('ok', 'unknown') or not result.get('last_effective_purchase'):
            return result
        store = self.last_purchase_store(args['member_id'], result.get('reference_date') or self.dataset['reference_date'])
        if store is not None and store not in set(identity['store_ids']):
            days = (result.get('dormancy_condition') or {}).get('threshold_days')
            result = {**result, 'last_effective_purchase': self.CROSS,
                      'dormant_days': (f'满足距最近有效购买 ≥{days} 天' if (result.get('dormancy_condition') or {}).get('matches') else f'不满足距最近有效购买 ≥{days} 天') if days else self.CROSS,
                      'cross_scope_figures': {'last_effective_purchase_hidden': True, 'rule': '最近有效购买发生在本账号范围外门店，只给是否满足沉睡条件，不给日期（老周 MSG-06841、MSG-06843）。'}}
        return result

    def scoped_relations(self, args, identity):
        if not self.in_scope(args.get('member_id'), identity):
            return self.member_denial(identity)
        allowed = identity['store_ids']
        if allowed is None:
            return self.relations(args)
        # Filter the full order list first, then page what this account may see, so page totals stay truthful.
        full = self.relations({**args, 'page': {'offset': 0, 'limit': 1000}})
        if full.get('status') not in ('ok', 'unknown'):
            return full
        page = args.get('page') or {}; offset, limit = page.get('offset', 0), page.get('limit', 100)
        orders = [o for o in full['orders'] if o.get('store_id') in set(allowed)]
        hidden = len(full['orders']) - len(orders)
        selected = orders[offset:offset + limit]
        out = deepcopy(full)
        out['orders'] = selected
        out['page'] = {'total': len(orders), 'returned': len(selected), 'offset': offset, 'limit': limit,
                       'next_offset': offset + len(selected) if offset + len(selected) < len(orders) else None,
                       'complete': offset == 0 and len(selected) == len(orders)}
        out['orders_scope_notice'] = {
            'account_scope': scope_text(identity), 'other_store_orders_hidden': hidden,
            'message': '按现有系统权限，只展示本账号管辖门店的订单；该会员在其他门店的订单明细不展示。'
                       '召回资格按全公司口径判断（跨店消费计入），本账号只看到是否满足条件，看不到含跨店消费的金额和日期（老周 MSG-06841、MSG-06843）。'}
        return out

def create_service(context):
    return CustomerScopedService(context)
