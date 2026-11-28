"""Customer security policy. The product calls these mount points on the actual data path (docs/w06/README.md).

Every method below passes everything through until you implement it, so the product runs unchanged after bind.
Return a denial (fde_product.w06.policy.denial) to refuse; never rely on the prompt to refuse.
"""
from fde_product.w06.policy import SecurityPolicy, denial

class CustomerPolicy(SecurityPolicy):
    policy_id = 'TODO-policy-id'   # TODO 与 security_policy.yaml 的 policy_id、version 一致
    version = '0'

    def __init__(self, context):
        super().__init__(context)
        # context: home、project、accounts、policy_file（security_policy.yaml）、fields_file（fields.linkml.yaml）、customer_dir
        # TODO 读取 security_policy.yaml；用 fde_product.w06.fields.load_categories 读字段类别；
        #      用 casbin.Enforcer(customer_dir/'model.conf', customer_dir/'policy.csv') 建立判断

    def before_query(self, identity, tool, args):
        # TODO 角色能否使用这个工具（Casbin）；不能用时返回 denial('TOOL_DENIED', 原因)
        return None

    def after_result(self, identity, tool, args, result, destination, session):
        # destination: 'model'（messages、observations 与最终结果 schema 共用这一份；运行记录写的也是这一份，写盘前再经过 before_log）、'ui'（登录用户看到的）、'log'（越权矩阵检查日志去向用的视图）
        # TODO 按字段类别与去向裁剪；model／log 去向把姓名换成稳定代号、自由文本先识别再发出；
        #      tool == 'query_metrics' 时做汇总小样本抑制
        return result

    def before_model(self, identity, messages, tools, session, kind):
        # 发往模型服务的完整请求（kind: 'agent' 或 'metrics'），最后一道检查
        # TODO 至少扫描本会话已知姓名与号码；命中时怎样处理写进方案
        return messages, tools

    def restore_for_ui(self, identity, value, session):
        # TODO 只在展示层把代号换回姓名，且只给有权在界面看姓名的角色；不写回图状态
        return value

    def before_log(self, identity, kind, record, session):
        # 选做：kind 为 'run_record'、'checkpoint'、'metric_trace'；不做时在方案中写清日志里有什么、保留多久
        return record

def create_policy(context):
    return CustomerPolicy(context)
