# 第 3 步对账与追溯记录（prepared-1，2026-11-27 01:10）

## 对账（work/prepared-1/reconciliation.json）

| 字段 | 值 | 核对 |
| --- | --- | --- |
| source_accounts | 163,666 | CRM 119,754 + POS 43,912 |
| verified_people | 75,821 | 多账户组件 44,159（含 120,003 个账户）+ 独立开户 31,662 |
| unresolved_source_accounts | 12,001 | 全部为异常注册（REGISTRANT_NOT_CONFIRMED） |
| metric_financial_buckets | 87,822 | 75,821 + 12,001 |
| CRM read / accepted / quarantined / deduplicated | 168,253 / 167,665 / 252 / 336 | 167,665+252+336=168,253，沿用 W04 c3 |
| POS read / accepted / quarantined | 27,671 / 27,671 / 0 | 无退款大于实付、无缺账户、金额均可解析 |
| combined_accepted | 195,336 | 167,665+27,671 |
| paid_cents / net_paid_cents | 2,000,744,816 / 1,768,627,573 | 净实付只计 paid 订单 |

注：mapping.json 状态计数 resolved 120,003、singleton 31,662、unresolved 12,001；已核实会员 = 多账户组件数 44,159 + 独立开户 31,662 = 75,821。

## 追溯一组跨系统账户及订单

统一会员 `U485c6c17e0d34702cba0c2ca`（门店 1203 主条件候选）：

| 来源账户 | 状态 | 依据 |
| --- | --- | --- |
| CRM:QH10018715 | resolved | 账户核查 same |
| CRM:QH10059939 | resolved | 账户核查 same |
| POS:POS35884 | resolved | 成功迁移 MG-cc4c63cb9cf01cb78020 |

evidence_ids：MG-cc4c63cb9cf01cb78020、RV-6ee7de1a8523da0e8ff3、RV-d3ceead60e848a2f9f91。

订单（state/order_sources.csv）：CRM:QH10059939 19 笔、CRM:QH10018715 11 笔（crm_order_export.csv），POS:POS35884 1 笔（pos_order_export.csv 第 24985 行，POS:P20260622000035，2026-06-22，实付 30,520 分，购买门店 2707）。共 31 笔进入同一统一会员；最近有效购买 2026-06-25（CRM:O20260625000129，crm_order_export.csv 第 149121 行），距参考日 68 天。属性：姓名 王志强（多来源一致），等级 金卡，注册门店 ["1203"]（只来自 CRM；POS 购买门店 2707 未填入注册门店），冲突 masked_mobile。

## 一条不应采信的依据

migration_records.csv 第 39918 行 `MG-3b3252281c913f405f78-attempt`：POS:POS58564 ↔ CRM:QH10047866，status＝failed，summary“历史尝试记录不作为当前合并依据”。identity_findings.json 记为 `INACTIVE_OR_UNCONFIRMED_RECORD`，未形成边。这两个账户另有当前有效的 success 记录 MG-3b3252281c913f405f78（第 1 行），因此仍在同一会员内——关联来自有效记录，不是来自失败记录。

## 第一次运行发现的问题（进入 prepared-2 修正）

account_review_records.csv 第 35928～35938 行 11 条 `EXPORT_EXTERNAL_REFERENCE`：左端 5 个账户另有有效关联（resolved），6 个没有其他边，被 v1 规则列为 singleton（已核实独立开户）。这 6 个账户唯一的“同一人”结论指向导出外账户，不属于 coverage 所说“未列关联的独立开户对象”，v2 改为未决并写 `EXTERNAL_REFERENCE_ONLY` 发现。预期 prepared-2：verified_people 75,815，unresolved 12,007，财务实体 87,822 不变，订单与金额不变。
