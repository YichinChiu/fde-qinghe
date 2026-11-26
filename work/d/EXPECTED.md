# D 组影响预期（写于运行前，2026-11-27 01:02）

改动：隔离副本 `work/d/customer/w05/solution.py`（基于正式 v2 规则）在 `member_attributes` 中，不再把脱敏手机号多值记为 `conflicts` 里的 `masked_mobile` 冲突；`masked_mobiles` 数组仍全部保留，`sources` 不变。

依据：W04 业务模型 2.1／5.8，脱敏手机号不作身份判断；一位会员可以有多个联系号码。对照方：客户材料 03 第三节要求“姓名、手机号等属性出现差异时保留来源和冲突”，所以正式版保留冲突；D 组只用来验证属性呈现规则确实被运行消费，验证后提交仍用正式版。

预期：
1. `prepared-d/state/members.jsonl` 中只有 `field=masked_mobile` 的冲突条目消失（prepared-1 时为 5,756 位已核实会员有此条目）；姓名冲突、等级冲突的人数与正式版完全相同。
2. `prepared-d/reconciliation.json` 与 `prepared-2/reconciliation.json` 完全一致（来源账户、已核实会员、未决、订单、金额）。
3. `state/mapping.json`、`order_sources.csv`、`policies.jsonl`、`identity_findings.json` 与正式版逐字节相同。
4. 对一位有手机冲突的会员调用 `get_member`：before（home-1）的 `attributes.conflicts` 含 masked_mobile；after（home-d）不含，`masked_mobiles` 两个号码都在，`display_name`、`tier`、`policy`、最近有效购买、沉睡判断不变。
5. 不放宽身份或联系限制，不修改原始订单。
