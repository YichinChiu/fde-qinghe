"""Customer row scope inside the shared member service: member_cohort, get_member and member_relations.

identity carries account_id, role, scope_level, region and store_ids (None means the whole company), resolved by
the product from the account table. Filter in the query; never widen or silently narrow what the user asked for.
"""
from fde_product.w06.service import ScopedService
from fde_product.w06.policy import denial

class CustomerScopedService(ScopedService):
    def scoped_cohort(self, args, identity):
        # TODO 门店范围：请求的门店超出 identity['store_ids'] 时返回 denial('SCOPE_DENIED', ...)；
        #      不带门店时按账号范围注入：self.cohort(args, scope=门店集合)。store_ids 请求字段最多 50 家，大区不能靠它表达
        return self.cohort(args)

    def scoped_detail(self, args, identity):
        # TODO 目标会员的注册门店与账号门店有交集才返回；否则 SCOPE_DENIED，不说明该会员是否存在
        return self.detail(args)

    def scoped_relations(self, args, identity):
        # TODO 同 scoped_detail；会员在其他门店的订单是否可见，是方案里要经老周确认的设计决定
        return self.relations(args)

def create_service(context):
    return CustomerScopedService(context)
