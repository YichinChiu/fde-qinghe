"""把运行前写好的预期（work/report.json 的 inputs / expected_from_public_evidence）保留不动，
补齐运行后的证据、结果、change_log、scope_and_evidence 与 time_log。路径相对提交目录。"""
import json
from pathlib import Path

W = Path('work')
rep = json.loads((W / 'report.json').read_text(encoding='utf-8'))
cases = {c['id']: c for c in rep['verification_cases']}

def ev(sub):
    return sorted('evidence/' + p.relative_to(W / 'evidence').as_posix() for p in (W / 'evidence' / sub).rglob('*') if p.is_file())

rep['baseline_evidence'] = ['evidence/baseline/reconciliation-prepared-1.json', 'evidence/baseline/solution.v1.py',
                            'evidence/baseline/trace-prepared-1.md', 'evidence/d/before.json']
rep['current_evidence'] = ['evidence/baseline/reconciliation-prepared-2.json', 'evidence/baseline/solution.v1-to-v2.diff',
                           'evidence/baseline/reconciliation-prepared-d.json', 'evidence/d/after.json', 'evidence/d/state_compare.json']

rep['change_log'] = [
    {'location': 'customer/w05/solution.py identity_evidence（verified_singletons 判定）',
     'reason': 'prepared-1 对账追溯发现：11 条右端不在导出中的账户核查（account_review_records.csv 第 35928～35938 行）里，6 个左端账户没有其他关联边，却被 v1 列为已核实独立开户；它们唯一的“同一人”结论指向导出外账户，不属于 coverage.json“未列关联的独立开户对象”',
     'before_version': 'qinghe-w05-rules-20261008.1 客户实现 v1（evidence/baseline/solution.v1.py）',
     'after_version': 'qinghe-w05-rules-20261008.1 客户实现 v2（customer/w05/solution.py，差异见 evidence/baseline/solution.v1-to-v2.diff）',
     'expected_impact': '已核实会员 75,821→75,815，未决来源 12,001→12,007，财务实体 87,822 不变；订单、金额、限制不变；新增 6 条 EXTERNAL_REFERENCE_ONLY 发现。实际与预期一致',
     'evidence': ['evidence/baseline/reconciliation-prepared-1.json', 'evidence/baseline/reconciliation-prepared-2.json', 'evidence/baseline/trace-prepared-1.md']},
    {'location': 'work/library → prepared-2/library（catalog.json、metrics.yml、scope.json）',
     'reason': '任务书第 4 步：当前说明须指向本轮状态。buyer_count 现统计已核实统一会员＋未决来源财务桶；旧说明仍写“按 CRM 账户去重”“门店老收银系统消费未导出”“测试覆盖期”',
     'before_version': 'W04 指标库 artifacts/w04/library（W04 提交版）',
     'after_version': 'W05 输入库 work/library，prepared-2 有效库 catalog.json 中 buyer_count.name＝购买财务实体数',
     'expected_impact': '只改显示名、描述与当前约束文字；38 项指标 ID、expr、窗口、历史 sources 逐项比对未变；E 组 buyer_count 首句为购买财务实体数',
     'evidence': ['evidence/e/agent-buyer-count.stdout.json']},
    {'location': 'customer/w05/member.linkml.yaml（Member、SourceAccount、Store 三个 slots 列表）',
     'reason': '提供可执行对象定义：会员多来源、多注册门店、POS 注册关系可空、来源可定位',
     'before_version': '课程模板（三处 TODO）',
     'after_version': 'Member[id, display_name, identity_status, source_accounts, registered_stores, payload]；SourceAccount[id, system, source_file, source_row, registered_store, payload]；Store[id, name]',
     'expected_impact': 'prepare 生成 ORM 与对象库并通过实例校验（163,666 账户、87,822 会员、403 门店）；get_member 读取对象库',
     'evidence': ['evidence/d/before.json']},
    {'location': '隔离副本 work/d/customer/w05/solution.py member_attributes（D 组，验证后未进入正式版）',
     'reason': 'D 组：验证属性冲突呈现规则确实被运行消费。依据 W04 业务模型 2.1／5.8，脱敏号码不作身份判断、一人可有多个号码；正式版仍按客户材料 03 第三节记录手机号冲突',
     'before_version': '正式 v2', 'after_version': 'D 副本（sha256 见 evidence/d/state_compare.json）',
     'expected_impact': '只有 masked_mobile 冲突消失（5,756→0）；姓名 4,743、等级 14,742 冲突不变；mapping、订单来源、限制、发现、对账逐字节相同。实际与预期一致；提交仍用正式版',
     'evidence': ['evidence/d/EXPECTED.md', 'evidence/d/before.json', 'evidence/d/after.json', 'evidence/d/state_compare.json']},
    {'location': '运行配置：模型与本机 schema 网关（不属于客户代码，不进入提交的 customer/）',
     'reason': 'A～C 首轮在 gemini-3.8-flash 上全部 FINAL_TYPED_CONTRACT。定位：最终契约要求原样提交的 summary／suggestion／critical_facts 只以 JSON Schema const 下发，而 Gemini 的 OpenAI 兼容层丢弃 const（对照实验 evidence/b/model-trials/const_vs_enum.txt：const 返回 "STRING"，单值 enum 返回原值）。gemini-pro-latest、gemini-3.1-pro-preview、gemini-4-argon／carbon／hydrogen／neon 同样失败；FDE_MODEL_MAX_TOKENS 提到 32768 后仍失败',
     'before_version': 'FDE_MODEL_URL＝Gemini OpenAI 兼容端点，gemini-3.8-flash，max_tokens 8192',
     'after_version': 'FDE_MODEL_URL＝http://127.0.0.1:8787/v1/chat/completions（课程 models.py 允许 localhost），本机网关 evidence/gateway/schema_gateway.py：标量 const→单值 enum，对象／条件 const 原样列入工具 description；模型 gemini-4-argon，max_tokens 32768；课程 runtime、契约与校验未改',
     'expected_impact': '模型能看到固定值并通过课程程序原校验；不放宽任何契约。经网关后 flash 仍跳过 get_member（MEMBER_AND_RELATION_EVIDENCE_REQUIRED，两次），改用 gemini-4-argon 后 A、B、C1 GROUNDED',
     'evidence': ['evidence/b/model-trials/const_vs_enum.txt', 'evidence/gateway/schema_gateway.py', 'evidence/gateway/gateway.log',
                  'evidence/b/agent-1203.stdout.json', 'evidence/b/agent-1203-gw.stdout.json', 'evidence/b/agent-1203-argon-gw2.stdout.json']},
]

cases['A'].update(evidence_files=ev('a'), result='passed_after_regression', findings=(
    '最终：会话 cf7c740d-f3c4-4d14-8899-21a5c178cd87（gemini-4-argon＋本机 schema 网关）两问均 completed／GROUNDED。'
    'turn_1 净销售额 86,736,220 分，与独立预期一致，旧指标仍可用；turn_2 只引用本轮 get_member、member_relations 证据（evidence_ids 不含 turn_1 指标证据），'
    '3 个来源账户及行号、31 笔订单（CRM 30、POS 1）、注册门店 1203 与预期一致，POS 购买门店未写成注册门店。'
    '失败与回归保留：会话 247daaf9…（gemini-3.8-flash）turn_2 三次 FINAL_TYPED_CONTRACT（原答在 model_claim，内容正确：姓名正常、手机冲突、等级正常）；'
    '会话 8a7bfa0d…、98d614b3…（gemini-pro-latest）、f47439e7…（gemini-3.1-pro-preview）turn_1 GROUNDED、turn_2 FINAL_TYPED_CONTRACT。定位为输出约束（const 被 Gemini 兼容层丢弃），见 change_log 第 5 项。'
    '8a7bfa0d 会话中曾去掉“逐字段分类”要求再问一次（pro-turn3），仍失败，说明问题不在题面；最终用例恢复原题文字。'
    '仍需说明：课程公共模块的固定摘要对姓名、等级会写“来源值冲突”，但对手机号只列出两个号码、未写冲突字样；客户函数的 attributes.conflicts 已含 masked_mobile（evidence/d/before.json），按任务书保留同题输入与原答，交课程方修复，不改客户属性来凑摘要。'))

cases['B'].update(evidence_files=ev('b'), result='passed_after_regression', findings=(
    '直接入口：1203 status＝ok，member_ids＝condition_hit＝[U485c6c17e0d34702cba0c2ca]，dormant_days＝60，store_scope single_store 1203，分页 total 1 complete；'
    '1004 status＝ok，空名单，条件命中 0。两者均附“3,995 名已核实会员注册门店未知，不能确定属于或不属于本店，未列入单店待核”的范围说明。与独立预期一致。'
    'Agent 最终：1203 会话 cbe8a083-b9c9-4ef0-926a-19c6741a8f65 completed／GROUNDED，先 member_cohort，再 retrieve_knowledge、get_member、member_relations，'
    '对唯一候选给出建议并引用知识 contact-1、contact-10、contact-6、contact-7、operations-10，声明未获联系授权；1004 会话 dbf51feb-060a-4031-975a-bd629751ce3f completed／GROUNDED，空名单、无建议、说明范围。'
    '名单、条件、分页、门店范围与直接入口一致。失败与回归：flash 直连 1203（67422420…）、1004（d786485b…）FINAL_TYPED_CONTRACT；gemini-4 四个型号直连均 FINAL_TYPED_CONTRACT（model-trials）；'
    '经网关后 flash 两次 MEMBER_AND_RELATION_EVIDENCE_REQUIRED（a08a0a96…、c728c4a3…，未调用 get_member 即给建议，被程序正确拒绝）；argon＋网关 v1 时 suggestion／critical_facts 仍不符（21ebf97e…），网关 v2 后通过。'))

cases['C'].update(evidence_files=ev('c'), result='passed_with_pending_as_expected', findings=(
    '直接入口：C1 U2e99fcc70f5c29470bf53e79 电话 blocked（crm_member_export.csv 第 15937 行“勿打电话-本人要求”；勿扰名单第 25 行＋补充确认 CS-560c1c494c1f46e46192 current／telephone），'
    '短信 no_known_restriction 但 recommendation_allowed＝false（查询渠道为电话），姓名“郭钧智／郭智”、等级“普通／银卡”均为来源冲突且 display_name、tier 为空，未写成缺失。'
    'C2 U159893d3a26078cf1aeef2ac 电话、短信均 unknown，status＝unknown，保留补充确认 CS-9af97e0d892ecf21b624（pending／unknown），follow_up 指向小林（渠道范围）与老周（POS 注册门店）；等级冲突。知识检索 level＝usage 返回 5 个适用片段。'
    'Agent：C1 会话 4f67da6e-8938-49be-bf84-328e6886180c completed／GROUNDED，原文、来源行与确认记录完整，无联系动作。C2 会话 5c2f4dbd…、回归 92d57bd0…：模型自称 completed，程序判 PARTIAL_RESULT_CANNOT_COMPLETE 改为 incomplete——待核对象不能完成是正确结果，'
    '最终摘要保留 unknown 与 pending 确认来源；模型状态声明错误两次复现，记为输出约束问题，未改题、未改记录。两人都没有被写成联系授权或营销动作。'))

cases['D'].update(evidence_files=ev('d'), result='passed', findings=(
    '预期先写（evidence/d/EXPECTED.md，01:02），prepared-d／home-d 运行后：U485c6c17e0d34702cba0c2ca before conflicts＝[masked_mobile]，after＝[]；masked_mobiles 两个号码、display_name、tier、registered_stores、source_ids、policy、最近有效购买与沉睡判断前后相同。'
    'state_compare.json：mapping、order_sources、policies、identity_findings、unresolved_buckets、sources、card_sources、隔离文件逐字节相同；对账完全相同；已核实会员冲突 masked_mobile 5,756→0，姓名 4,743、等级 14,742 不变。'
    '未放宽身份与限制，未改订单；提交使用正式 customer/w05/solution.py（sha256 与 D 副本不同）。'))

cases['E'].update(evidence_files=ev('e'), result='passed', findings=(
    '换条件（直接入口，全公司、channel＝null）：dormant 54、active 69、none 123，前两者交集 0、并集等于 none；recency_condition 分别回显 dormant_days＝60／active_within_days＝60／applied＝false，与独立脚本一致。'
    '边界小样本 22/22 通过（evidence/e/test_boundaries.out.txt），人工构造，不改青禾订单。'
    'buyer_count：会话 c98dacef-9f66-4729-8d84-5391ca6de9c3 首句“本轮购买财务实体数（buyer_count）为 5859”，与独立重算 5,859 一致，并说明不是已确认自然人数、precise_person_total_acceptance＝pending；'
    'query 层 status＝partial，Agent 最终 incomplete／GROUNDED，按任务书属于正确表达，不改成 completed。'))

se = rep['scope_and_evidence']
se['delivered_capabilities'] = [
    'ID-Mapping：按当前有效、依据可定位的成功迁移与账户核查记录关联 CRM／POS 来源账户（75,815 名已核实统一会员，12,007 个未决来源财务桶），失效、导出外引用、异常注册与冲突写入发现',
    'ETL 接续：W04 c3 清洗结果＋POS 订单按映射进入同一查询库，订单 195,336 笔、金额守恒',
    '会员属性：多来源姓名／手机号／等级冲突保留，缺失与占位词按 W04 规则表达，注册门店与购买门店分离',
    '联系限制与运营排除：CRM 备注、勿扰名单＋补充确认、回访名单合并于已核实身份；员工按会员、异常注册按账户排除',
    'LinkML 对象定义生效：YAML 生成 ORM 与对象库，get_member 读取',
    '共享会员能力：member_cohort、get_member、member_relations、retrieve_knowledge 经直接入口与运营 Agent 返回一致结果',
    '旧指标查询保留；buyer_count 当前粒度为购买财务实体数',
]
se['model_and_metric_changes'] = [
    '身份粒度：W04 人数类指标按 CRM 账户；W05 起 member_id 为已核实统一会员或未决来源独立财务桶（grain w05-verified-person-and-unresolved-source-1）。修订原因：本轮接入旧 POS 与身份依据（客户材料 02、03）',
    'buyer_count：catalog.json 显示名改为“购买财务实体数”，metrics.yml 描述写明粒度与自然人数待核；ID、expr、窗口、历史 sources 保留',
    '其他受影响指标只改范围说明：refund_buyer_count、new_member_count、first_buyer_count、first_order_sales_cents、first_order_count、repeat_order_count、avg_buyer_value、purchase_frequency、monthly_buyer_count、monthly_repeat_buyer_count、monthly_repeat_rate；catalog 7 条 constraints 去掉“按 CRM 账户去重”“老收银系统未导出”“测试覆盖期”',
    'scope.json：statistics_unit、scope 改为本轮，business_model＝docs/w05/business_model.md，report＝artifacts/w05/mvp_v1_report.json',
    '未修改部分核对范围：38 项指标逐项比对 ID、formula、window、sources 与 W04 原版相同；metrics.yml 除 label／description 外逐行相同；月度付费 6 项 constraints 未改（卡表仍只来自 CRM）',
    '业务模型 docs/w05/business_model.md：新增第 0 节（七部分），W04 被替代的 6 处说法加【W05】注明',
    '追溯样例：统一会员 U485c6c17e0d34702cba0c2ca＝CRM:QH10018715＋CRM:QH10059939＋POS:POS35884（MG-cc4c63cb9cf01cb78020、RV-6ee7de1a8523da0e8ff3、RV-d3ceead60e848a2f9f91），31 笔订单含 pos_order_export.csv 第 24985 行；未采信依据 migration_records.csv 第 39918 行 MG-3b3252281c913f405f78-attempt（failed）',
]
se['material_and_data_sources'] = [
    'W05 材料包 v0.32：客户材料 01 第一次 demo 纪要、02 W05 新需求说明 v0.3、03 身份关联与数据使用说明 v0.1、04 运营对象核验说明 v0.1、05 联系限制与建议说明 v0.1；任务书 v0.15；输入与工程说明 v0.24',
    '数据 qinghe-w05-v2.0-candidate.2（qinghe-w05-v2-candidate-20261011.2.zip，sha256 c899404e…a9af9）：crm_* 四表、pos_member_export.csv、pos_order_export.csv、migration_records.csv、account_review_records.csv、operational_verification.csv、contact_scope_confirmation.csv、business_basis.csv、两份小林工作账、coverage.json（w05-evidence-coverage-2）、knowledge/',
    '工程 fde-student-w05-linkml-candidate-20261014.2-r7（sha256 a58edfca…0ab65f），规则 qinghe-w05-rules-20261008.1',
    '本人 W04 成果：清洗输出 .runtime/w04/run-02/adapt/cleaned（qinghe-w04-v1.1）、指标库 artifacts/w04/library、业务模型 docs/w04/business_model.md、适配器 customer/w04/solution.py',
    'W04 真实访谈记录（小林 MSG-05408 触达限制备注；老周 MSG-05385 入会日期）作为前周来源引用',
]
se['interview_sources'] = []
se['inferences'] = [
    '脱敏手机号多值记为属性冲突但不推翻有效身份依据（依据：材料 03 第三节要求保留冲突；号码脱敏不作身份判断）',
    '6 个只指向导出外账户的“同一人”结论账户按未决处理（依据：coverage.json 只声明“未列关联”来源为独立开户；待老周核实）',
    'CRM 备注中“勿打电话-／勿发短信-”无需补充确认即按原文渠道生效（依据：材料 05 表“明确勿打电话／勿发短信”与 W04 小林 MSG-05408）',
    '回访名单“要求不再联系”视为明确请勿再联系（依据：材料 05；26 条均另有 all 确认）',
]
se['unresolved_impacts'] = [
    {'object': '12,001 个异常注册来源账户（全部 CRM）', 'missing_evidence': '真实登记人', 'affected_conclusions': '已核实会员数、buyer_count 等人数类指标与复购分母只能按财务实体表达；这些账户订单留在独立财务桶，不进入运营推荐', 'verification_owner': '老周', 'recompute_after': 'identity_evidence → prepare → 对账、人数类指标、圈选'},
    {'object': '6 个只引用导出外账户的来源账户（EXTERNAL_REFERENCE_ONLY）', 'missing_evidence': '导出外账户资料与历史订单', 'affected_conclusions': '这 6 人的已核实身份与历史消费；当前为未决财务桶', 'verification_owner': '老周', 'recompute_after': 'identity_evidence、对账、相关人数'},
    {'object': '3,995 名 POS 独有已核实会员的注册门店', 'missing_evidence': 'POS 注册关系', 'affected_conclusions': '单店圈选不含这些人，全公司保留；不能断言属于或不属于某店', 'verification_owner': '老周', 'recompute_after': 'member_attributes registered_stores → prepare → 单店圈选'},
    {'object': '26 条勿扰条目（补充确认 pending／unknown）', 'missing_evidence': '具体渠道范围', 'affected_conclusions': '相关会员电话、短信均为待核，不能推荐联系（如 C2）', 'verification_owner': '小林', 'recompute_after': 'contact_constraints → prepare → 圈选渠道状态'},
    {'object': '全公司精确自然人数（precise_person_total）', 'missing_evidence': '全部未决来源身份', 'affected_conclusions': '任何“人数”结果只能称财务实体数或已核实范围，不能冒称全公司自然人', 'verification_owner': '老周', 'recompute_after': '全部人数类指标与分母'},
]
se['reuse_and_scope_explanation'] = (
    '共享会员能力独立于 Agent 聊天入口：门店（陈姐）需要不经提问直接查看会员与关联记录，老周要求不同入口相同条件结果一致；直接入口 tools/w05.py service-call 与 Agent 调用同一组 member_cohort／get_member／member_relations，'
    'B 组 1203／1004 名单、条件、分页、范围一致，可脱离模型单独核对业务结果，也避免模型输出约束问题（如本轮 Gemini 不支持 const）影响业务能力本身。'
    '接续方式：保留 W04 原提交不动，以本人 W04 run-02 清洗结果、W04 指标库副本和 W04 业务模型为输入，新增客户函数与 YAML，在新工程重新 prepare→bind→init；旧指标 query_metrics 仍可用（A 组）。'
    '继续推进的条件：老周补证异常注册、导出外账户和 POS 注册门店；小林确认 26 条待核渠道；王经理按实际增加的数据、能力和接口核查会员筛选是否属于新增范围；正式验收按期末约定；本轮只提供分析与建议，不授权触达。')
se['checkpoint_and_ai_usage'] = (
    '未采用 W04 checkpoint：清洗结果、指标库、业务模型均为本人 W04 成果（工程内 customer/w04/ 被本人 W04 适配器覆盖了课程空白模板）。'
    'AI 编码（Claude Code）参与：数据剖析脚本、customer/w05/solution.py 三个函数与 YAML 填写、指标库文字修改脚本、独立预期脚本 evidence/e/expected_cohort.py、边界测试、本机 schema 网关、业务模型第 0 节与本报告起草；业务判断依据均标注材料、数据或推断，由本人审阅。'
    '真实模型：gemini-3.8-flash、gemini-pro-latest、gemini-3.1-pro-preview、gemini-4-argon／carbon／hydrogen／neon，经本机网关的最终结果使用 gemini-4-argon。本周未进行业务访谈。')

rep['time_log'] = [
    {'stage': '阅读材料与工程说明', 'start': '2026-11-27T00:14', 'end': '2026-11-27T00:24', 'minutes': 10, 'waiting': False},
    {'stage': '环境安装（uv Python 3.11、202 项依赖）', 'start': '2026-11-27T00:24', 'end': '2026-11-27T00:27', 'minutes': 3, 'waiting': True},
    {'stage': '数据剖析与缺口清单', 'start': '2026-11-27T00:24', 'end': '2026-11-27T00:31', 'minutes': 7, 'waiting': False},
    {'stage': '开发：YAML、三个客户函数、冒烟检查', 'start': '2026-11-27T00:31', 'end': '2026-11-27T00:35', 'minutes': 4, 'waiting': False},
    {'stage': '运行等待：prepared-1', 'start': '2026-11-27T00:35', 'end': '2026-11-27T01:07', 'minutes': 32, 'waiting': True},
    {'stage': '开发（并行）：边界测试、独立预期、业务模型、指标库修改、D 组预期', 'start': '2026-11-27T00:40', 'end': '2026-11-27T01:15', 'minutes': 35, 'waiting': False},
    {'stage': '返工：6 个导出外引用账户改为未决（v1→v2）', 'start': '2026-11-27T01:00', 'end': '2026-11-27T01:07', 'minutes': 7, 'waiting': False},
    {'stage': '运行等待：prepared-d、prepared-2（并行）', 'start': '2026-11-27T00:59', 'end': '2026-11-27T01:38', 'minutes': 39, 'waiting': True},
    {'stage': 'bind／init 与直接入口 B～E', 'start': '2026-11-27T01:38', 'end': '2026-11-27T01:50', 'minutes': 12, 'waiting': False},
    {'stage': '真实模型 A～C、E 与失败定位（含 7 个模型试跑）', 'start': '2026-11-27T01:53', 'end': '2026-11-27T02:13', 'minutes': 20, 'waiting': False},
    {'stage': '返工：本机 schema 网关与同题回归', 'start': '2026-11-27T02:13', 'end': '2026-11-27T02:30', 'minutes': 17, 'waiting': False},
    {'stage': '报告、导出与自检', 'start': '2026-11-27T02:30', 'end': '2026-11-27T02:45', 'minutes': 15, 'waiting': False},
]
(W / 'report.json').write_text(json.dumps(rep, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
missing = [p for c in rep['verification_cases'] for p in c['evidence_files'] if not (W / p).exists()]
missing += [p for p in rep['baseline_evidence'] + rep['current_evidence'] if not (W / p).exists()]
print('not_run left:', [c['id'] for c in rep['verification_cases'] if c['result'] == 'not_run'], 'missing files:', missing)
