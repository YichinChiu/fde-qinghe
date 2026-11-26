# W05 学员工程说明

> 工程版本 `w05-linkml-candidate-20261014.2`（2026-10-14）。相对 `20261013.2` 只扩展圈选条件：新增会员等级、注册日期、一次多家注册门店、同一指标的两期对比四类可选条件，结果说明按实际条件生成；其余表达不了的条件仍由 `unsupported_conditions` 申报并拒绝出名单。原请求仍然有效，结果不变。客户函数、YAML 模板、依赖锁和其余三个工具保持，逐文件哈希见 `MANIFEST.json`。
> 数据版本 `qinghe-w05-v2.0-candidate.2`，规则版本 `qinghe-w05-rules-20261008.1`。作业做什么、交什么，以材料包里的《作业任务书》和《输入与工程说明》为准；本文只说明这份工程怎样安装和运行。

## 一、你要完成的部分

课程方提供输入读取、图冲突、完整聚合分页、最近有效购买、共享服务、LlamaIndex 知识索引、LinkML 模型生成与对象装载、绑定和 checker。你要完成两处：

1. 在 `customer/w05/solution.py` 完成 3 个业务函数。
   - `identity_evidence(accounts,materials)`：输出带来源行、依据、规则版本的 same／different／unresolved 边，以及有核验依据的独立开户对象；不能把所有无边来源都默认为自然人。
   - `member_attributes(member_id,source_records)`：保留属性冲突、来源及全部注册门店关系。
   - `contact_constraints(member_id,source_records,materials,channel)`：按依据、核验范围、覆盖和渠道形成限制与待核结论。
2. 在同目录的 `customer/w05/member.linkml.yaml` 填写 `Member`、`SourceAccount`、`Store` 三个类的字段／关系列表，并删除对应的 TODO 注释。先用独立例子练习的路径见[手工模型说明](手工模型说明.md)。

包里这两处只有 TODO，未完成时 `prepare` 会明确失败，没有教师答案回退。教师参考实现、隐藏的底层生成文件、名单、验证输出和私有模型配置都不在包内。

## 二、安装

使用 Python 3.11（验证版本 3.11.13），在解压后的工程根目录新建独立虚拟环境，安装本包的 `requirements-w05.lock.txt`，共 202 项锁定依赖，不要求理解依赖树。本机如果配置了 pip 的 user 安装，执行时设 `PIP_USER=false`。模型生成的缓存只落在工程内的 `.cache/pystow`。

```sh
python3.11 -m venv .venv
PIP_USER=false .venv/bin/python -m pip install -r requirements-w05.lock.txt
.venv/bin/python -m pip check
source .venv/bin/activate
mkdir -p work
```

Windows：先在 PowerShell 执行 `setx PYTHONUTF8 1`，关闭并重新打开所有 PowerShell 窗口后再安装和运行；不开启 UTF-8 模式，读取课程文件时会报 `UnicodeDecodeError: 'gbk' codec can't decode`。建环境用 `py -3.11 -m venv .venv`，其余命令把 `.venv/bin/python` 换成 `.venv\Scripts\python.exe`，`PIP_USER=false` 前缀改为先执行 `$env:PIP_USER="false"`；激活用 `.venv\Scripts\Activate.ps1`，提示执行策略限制时不激活，后面的 `python` 直接写成 `.venv\Scripts\python.exe`。

直接调用和本地准备不需要模型网关。运行 Agent（`tools/product.py run`、`serve`）时，用自己的环境变量 `FDE_MODEL_URL`、`FDE_MODEL_KEY`、`FDE_MODEL_NAME` 提供模型配置，兼容调用默认 `FDE_MODEL_PROFILE=compatible`。URL 填服务提供的实际完整调用地址，模型名和密钥按自己的授权配置。工程不自动读取 `.env`，不提供内置凭据或脚本模型回退；缺少配置会报错，不能把本地直接调用算成 A～C 组的真实模型验证。不要把密钥放进 JSON 模板、提交或运行输出。

## 三、运行顺序

按下面的顺序执行。所有命令从工程根目录运行，请求文件里的相对路径也按这个目录解析。`tools/w05.py` 一律要求新的输出路径，目标已存在会报 `NEW_OUTPUT_REQUIRED`。下面的 `YOUR_*` 都换成自己的实际路径；空白请求模板在材料包的「模板」目录里。

| 顺序 | 命令 | 作用 |
| --- | --- | --- |
| 1 | `tools/w05.py prepare` | 接续 W04 清洗结果，加入 POS 和本轮业务记录，建立来源映射、查询库、知识索引和对象库 |
| 2 | `tools/w05.py bind` | 把准备目录、客户代码和模型绑定到一个新的运行目录（home） |
| 3 | `tools/product.py init` | 初始化这个运行目录 |
| 4 | `tools/w05.py service-call`、`tools/product.py run` | 直接调用业务能力，或通过运营 Agent 调用 |
| 5 | `tools/w05.py export` | 导出提交目录 |
| 6 | `tools/w05_check.py` | 公开自检 |

模型、代码、数据、规则或知识改了以后，从第 1 步起用新的准备目录和新的 home 重做。旧数据库、缓存、索引、生成物和绑定不能代替新目录复跑。例外只有一种：课程方发布新版工程时，按第七节的接续说明处理，只有那里写明可以沿用准备目录，并且自己的准备输入（客户函数、YAML、业务模型、指标库、W04 清洗结果、数据）都没有改时，才沿用原准备目录。

### 1. 准备

`prepare.json` 有四个字段，路径由自己填写：

```json
{"raw":"YOUR_RAW_DIRECTORY","w04_cleaned":"YOUR_W04_C3_CLEANED_DIRECTORY","library":"YOUR_W03_W04_LIBRARY_DIRECTORY","code":"YOUR_CUSTOMER_SOLUTION_FILE"}
```

```sh
python tools/w05.py prepare --input prepare.json --output YOUR_NEW_PREPARED
```

保留自己的 W03 指标库及 W04 c3 清洗结果。青禾 v2 的 6 份 c3 源表／工作账与原版逐字节相同；准备过程先核对 W04 输出的源哈希与清洗表哈希，再加入 POS 和本轮业务记录。已有的 W04 导入、隔离和去重规则继续生效，原始卡记录可通过关系接口核查，但不会自动进入原财务指标。W04 c3 checkpoint 和数据包单独领取，不在本工程内。

`prepare` 会读取与 `solution.py` 同目录的客户 YAML，调用标准生成器，校验来源实例并建立对象库。准备产物包含 `cleaned/`、`library/`、实际的 dbt／DuckDB／MetricFlow `project/`、`state/`、`knowledge-index/`、`objects/` 与 `reconciliation.json`。`state/` 保存来源账户、订单／卡关联、未决来源及运营规则；原表不改写。用之前准备目录里的 `library/` 再次准备时，指标说明不会重复追加。

`prepare`、`export` 和 `tools/w05_model.py` 的输出都必须是新路径。中途失败时，本次新建的输出目录会被删除，不留下半成品；按报错修正后，可以用同一路径重跑。

更新自己当前有效的指标库时，只把 `buyer_count` 在 `catalog.json` 里的显示名改为“购买财务实体数”，并在该项当前的 definition 与 `metrics.yml` 的 `description` 里写明统一会员／未决来源桶这一粒度；原指标 ID、公式和来源历史原文保持。

### 2. 绑定与初始化

`bind.json` 有三个字段：

```json
{"prepared":"YOUR_NEW_PREPARED","home":"YOUR_NEW_HOME","customer_code":"YOUR_CUSTOMER_SOLUTION_FILE"}
```

```sh
python tools/w05.py bind --input bind.json --output YOUR_NEW_BIND_RESULT.json
python tools/product.py init --home YOUR_NEW_HOME
```

`bind` 校验模型与准备批次，使用相对路径锁定模型、客户代码、生成物、数据库、知识和规则；之后每次业务调用都会检查这些冻结的依赖，已经创建的服务也拒绝变更。`init` 保留原产品的独立基础样例库，以满足产品存储初始化；W05 绑定后实际注册 `query_metrics` 与 4 个会员工具，当前客户结果来自同一青禾工程，原样例的标签动作不在这组工具中。已有绑定的 home 不会被自动覆盖；换版本用新的 home，保留历史记录。没有 W05 绑定时，原 W03／W01 入口继续可用。

### 3. 直接调用

直接调用与 Agent 使用同一服务。圈选请求示例：

```json
{"name":"member_cohort","args":{"store_id":"某门店","reference_date":"2026-09-01","start":"2025-09-01","end":"2026-09-01","dormant_days":60,"metric_filters":[{"metric":"net_sales_cents","op":"gte","value":300000}],"channel":"sms","page":{"offset":0,"limit":100}}}
```

```sh
python tools/w05.py service-call --binding YOUR_NEW_HOME/member-binding.json --input call.json --output YOUR_NEW_RESULT.json
```

`member_cohort` 支持的条件如下，沉睡召回只是其中一种组合：

| 条件 | 字段 | 说明 |
| --- | --- | --- |
| 指标条件 | `metric_filters` | 1～3 条，同时满足；只有填了两期对比时可以不填。`metric` 取当前指标库里能按会员计算的指标 ID，`op` 为 `gte`／`gt`／`lte`／`lt`／`eq`，`value` 按该指标原单位填写。同一指标可以各给一条下限和上限，例如净消费不少于 1,000 元且不足 3,000 元 |
| 指标窗口 | `start`、`end` | 必填，含起始、不含结束，`end` 不晚于参考日 |
| 最近有效购买间隔 | `dormant_days`、`active_within_days` | 都可以不填。`dormant_days` 表示距参考日至少满 N 天，`active_within_days` 表示不足 N 天；两个都填时表示一个区间，`dormant_days` 必须小于 `active_within_days`。都不填时不按购买间隔筛选 |
| 注册门店 | `store_id`、`store_ids` | `store_id` 填一家门店，或填 `null` 表示全公司。`store_ids` 填 1～50 家门店的列表，任一门店有注册关系即在范围内，同一人只列一次；两个字段不能同时填。列表里有不存在的门店时返回 `STORE_NOT_FOUND`，并在 `missing_store_ids` 里指出是哪几个 |
| 会员等级 | `tiers` | 可以不填。填 1 个或多个等级，表示属于其中任一等级；取值用当前数据里的等级原值，不在数据里的值返回 `TIER_VALUE_NOT_IN_DATA` 和可用取值，不当作零命中 |
| 注册日期 | `registered_from`、`registered_before` | 都可以不填，可以只填一边。含起始、不含结束。注册日期取来源 CRM 已知入会日期的最早值 |
| 两期对比 | `comparison` | 可以不填。`metric` 为对比的指标，`baseline_start`／`baseline_end` 为基期窗口（含起始、不含结束），本期就是上面的指标窗口，基期必须在本期之前、两者不重叠；`direction` 为 `decrease`（下降）或 `increase`（上升）；`min_ratio` 为变化幅度下限，按基期值的比例填写，下降不少于 50% 填 `0.5`；`min_baseline_value` 是可选的基期值下限，按指标原单位填写 |
| 联系渠道 | `channel` | `telephone`／`sms`／`all`，或填 `null` 只做条件分析 |
| 参考日 | `reference_date` | 必须等于当前准备批次的参考日 |
| 无法表达的条件 | `unsupported_conditions` | 用户提出、但上面各项表达不了的条件，按原话逐条填写。只要填了，圈选就返回 `unsupported`／`CONDITION_NOT_SUPPORTED`，不给名单；这时其余条件字段可以留空，例如没有任何指标条件也可以，但 `reference_date`、`start`、`end` 仍然必填，格式本身不对的字段（例如空的等级列表）仍按参数错误返回 |

最小的申报请求：

```json
{"name":"member_cohort","args":{"reference_date":"2026-09-01","start":"2025-09-01","end":"2026-09-01","unsupported_conditions":["只筛选悦享年卡会员"]}}
```

几个换条件的例子：近 12 个月净消费不少于 3,000 元的全部会员，去掉 `dormant_days` 即可；近 30 天内买过的会员，填 `"active_within_days":30`；沉睡满 60 天但不足 180 天，两个字段同时填；只看金卡和银卡会员，填 `"tiers":["金卡","银卡"]`；2025 年注册的会员，填 `"registered_from":"2025-01-01","registered_before":"2026-01-01"`；两家门店合并查询，去掉 `store_id`，填 `"store_ids":["1203","2656"]`。

两期对比的请求示例，近半年净消费比前半年下降不少于 50%、且前半年净消费不少于 1,000 元的全公司会员：

```json
{"name":"member_cohort","args":{"store_id":null,"reference_date":"2026-09-01","start":"2026-03-01","end":"2026-09-01","metric_filters":[],"comparison":{"metric":"net_sales_cents","baseline_start":"2025-09-01","baseline_end":"2026-03-01","direction":"decrease","min_ratio":0.5,"min_baseline_value":100000},"channel":null,"page":{"offset":0,"limit":100}}}
```

新增条件的边界：

- **等级或注册日期未知的会员不会被丢掉**。 等级在来源冲突或没有记录时为未知，注册日期对 POS 独有会员为未知。其余条件都满足、所要求的属性未知的已核实会员，列在 `attribute_pending_members` 里，不计入条件命中；其中没有被运营排除、所查渠道没有被阻断的，同时并入 `unknown_members` 待核，结果状态为 `partial`。属性已知且不符合的会员不入选，也不待核。
- **两期对比只在基期有该指标记录的会员中筛选**。 本期没有记录时按 0 计，所以降到 0 的会员会入选；基期值不大于 0 时比例没有定义，不入选，人数在 `comparison_condition.non_positive_baseline` 里给出。基期没有记录的会员（例如本期才第一次购买）不在对比范围内。
- **两期对比只接受可加总的指标**，即指标库里类型为 simple、能按会员计算、不属于月度类的指标，例如净消费、有效订单数；比率类和月度类指标返回 `COMPARISON_METRIC_NOT_SUPPORTED`。基期窗口超出数据覆盖时按指标引擎的原规则拒绝。
- **同时填了两期对比和指标条件时**，指标条件作用于本期窗口；在基期候选范围内，本期没有记录的可加总指标按 0 计，比率类指标没有值、不满足任何条件。
- 每名入选会员的 `comparison` 给出基期值、本期值和变化比例；`comparison_condition`、`attribute_conditions`、`store_scope` 回显本次实际使用的条件。

**没有两期对比时，圈选只在指标窗口内有相应指标记录的会员中筛选**。 像「净消费不足 1,000 元」这种只有上限的条件，窗口内没有任何订单的会员不会出现在结果里，尽管按 0 计算他们满足条件。遇到这种情况，结果的 `candidate_scope.zero_value_members_omitted` 为 `true`，结果说明里也会写明这部分人没有被统计；核对和引用这类名单时要带上这句范围说明，不能说成「全部消费不足 1,000 元的会员」。

下列条件本版不支持：会员卡相关的条件（卡种、购卡金额、生效或到期日期）；条件之间的「或」；除上面这一种基期对比以外的多个窗口；只支持完整自然月的月度类指标；超过 3 条指标条件；不带任何指标条件、只按等级或门店等属性列会员；与当前准备批次不同的参考日。遇到这类要求时，把用户原话填进 `unsupported_conditions`，圈选不给名单，最终回答不能是 `completed`，应向用户说明缺口；不能丢掉这些条件后按剩下的条件照常圈选。返回的 `recency_condition`、`attribute_conditions`、`store_scope`、`comparison_condition` 和结果说明会写明本次实际使用的条件，核对 Agent 的回答时逐项对照用户提出的条件，确认没有被漏掉的。

另外 3 个工具是 `get_member`（`member_id`、可选 `channel`）、`member_relations`（`member_id`、可选 `page`）、`retrieve_knowledge`（`query`、可选 `reference_date`／`context`／`level`／`limit`）。具体参数由绑定模块的 schema 校验。圈选先完整聚合和判断，返回每名当前页候选的实际指标值与最近购买，再稳定分页，不能把首批 50 条当成全部。没有设置购买间隔条件时，覆盖期内没有有效购买的会员其最近购买为空。返回结果带数据、规则、粒度、代码依赖版本及内容证据哈希。

知识检索使用真实的 LlamaIndex 本地关键词索引，没有外部嵌入；段落原文、层级、版本、有效期、适用条件和哈希随结果返回，不声称语义向量检索。`level` 与 `context` 怎样取值见材料包《输入与工程说明》的「知识检索的层级与上下文」。

### 4. 通过 Agent 运行

```sh
python tools/product.py run --home YOUR_NEW_HOME --text '查询当前客户指标或圈选会员'
python tools/product.py serve --home YOUR_NEW_HOME --port 8765
```

要在命令行里保持同一个 Agent 会话，从第一次 `run` 的输出里取得实际的会话 ID，后续调用用 `--session` 传入。运行结果完整另存，不能只复制摘要。所有调用只做分析和建议，不使用 `--actions` 动作开关。

最终产品结果为结构化 JSON。正式青禾优先通过 `submit_member_analysis` 响应通道提交，纯 JSON 也须满足同一个严格 schema；当前会员／边界集合和证据 ID 受 schema 及程序校验，不能只在 summary 里提到名单或引用历史轮次。这个通道不新增业务能力、客户 TODO 或作业，原四个业务能力保持。未知、冲突、覆盖不足或分页不完整时不能 completed。圈选名单与边界集合必须一致；建议逐人引用详情、关系及适用知识节点，程序的 `recommendation_allowed` 必须为 true。模型填写的检索 `context` 不能独自授予许可；`actual_contact_authorized=false` 不能改写为已获联系授权。

### 5. 导出与自检

`export.json` 有四个字段：准备目录、填好的报告、客户 `solution.py` 和本次的 `member-binding.json`。

```json
{"prepared":"YOUR_NEW_PREPARED","mvp_report":"YOUR_COMPLETED_MVP_REPORT_FILE","customer_code":"YOUR_CUSTOMER_SOLUTION_FILE","binding":"YOUR_NEW_HOME/member-binding.json"}
```

```sh
python tools/w05.py export --input export.json --output YOUR_NEW_SUBMISSION
python tools/w05_check.py --submission YOUR_NEW_SUBMISSION --prepared YOUR_NEW_PREPARED --binding YOUR_NEW_HOME/member-binding.json --output YOUR_NEW_CHECK.json
```

导出生成 `artifacts/w05/member_master.csv`、`reconciliation.json`、`ontology.yaml`、`mvp_v1_report.json`，并自动带上 `customer/w05/solution.py`、`member.linkml.yaml`、`requirements-w05.lock.txt`、`model-build.json`、`model-binding.json`。生成物与对象数据库可以重建，不必提交。其他实际依赖、`artifacts/w05/library/`、`artifacts/w05/state/`、`docs/w05/business_model.md`、报告引用的实际证据文件、复现请求及 `artifacts/w05/precheck.json` 仍按任务书补齐。

报告需填写 `baseline_evidence`、`current_evidence`（相对提交目录的原始文件路径）、`change_log`、`data_version`、`rules_version`、`pending`，`formal_acceptance` 保持 false。不得预填通过，不提交教师名单。`verification_cases`、`scope_and_evidence`、`time_log` 是同一份报告的记录区，公开 checker 不对其业务语义评分，由课程评分标准人工核查。

checker 检查结构、已提交映射的一致性、金额守恒、版本、可运行能力与证据文件是否存在，再检查模型源、生成批次、当前绑定及不可重定位的请求路径。它不内置教师的名单或精确总数，passed 不能证明匹配规则正确、模型建议正确或客户验收通过。

## 四、业务规则摘要

完整规则以材料包的客户材料和任务书为准，这里列出工程实现所依据的要点。

本轮沉睡召回任务的条件是参考日 2026-09-01、净消费窗口 `[2025-09-01,2026-09-01)`、至少 300,000 分、最近有效购买距参考日至少 60 天。这组取值是一次任务的条件，不是接口的固定入口：指标、阈值、窗口、购买间隔、门店和渠道都可以按上面的条件表更换；不写死名单，不修改订单。业务核验是参考日快照，换参考日须先重建对应的核验快照，不能沿用过期结论。

身份只能使用有效的成功迁移及当前账户核查的指定对象结论。姓名／脱敏手机仅是待核线索；失败、撤回、过期记录不自动合并；新的登记时间不自动替代旧证据；只有明确生效的替代关系才退役原记录。导出外账户保留引用，不能伪造行。

已确认的员工／异常核验按账户或会员范围用于运营排除；疑似、冲突、无覆盖保持待核。运营排除不删除订单，不扣减财务。未决来源以独立财务桶保留，不能计作已验证的自然人；人数及涉及人数分母的旧指标会返回 partial，精确自然人数仍需业务补证。本周交付已核实范围及未决影响，不要求消除全部未决项。金额、订单及原语义模型仍使用 MetricFlow，不另造计算引擎。

CRM 与工作账的限制共同生效，补充说明定位原条目；明确禁止不能被未知范围、“可联系”或较新的日期解除。未指定渠道时返回各渠道范围，不给单一的可联系总数。程序只分析和给业务复核建议，不执行联系、发券或标签动作。

注册门店来自各来源账户，保留多店，在公司及单店各自去重。POS 独有账户的注册门店和注册日期为空，不能用购买门店替代；单店只提示未知关系的范围，不把全部未知人员重复列入每家店的待核，也不断言他们不属于该店。

## 五、结果字段怎样读

来源姓名／等级有冲突时，公共摘要会明确说明冲突，不替你选择冲突值。W05 未分组的 `buyer_count` 从回答首句说明购买财务实体数，精确自然人数保持 pending。

### 卡字段、决定依据及校验范围

`member_relations.cards` 保留 `raw`、来源账户／文件／行号，同时增加 `semantics`：`purchase_amount.value` 是以元为单位的十进制字符串（`unit=CNY`，原字段 `pay_amt`），`effective_date`、`expiry_date`、`stop_date` 分别来自 `st_dt`、`ed_dt`、`stop_dt`。每项带 `source_field` 和 `known/missing/invalid` 状态；缺失或非法值为 null。日期没有推定到期边界或当前可用状态。`financial_status` 沿用实际的 W04 卡表接受／隔离结果，关系接口仍展示被隔离的原记录；购卡金额不自动进入订单净消费。

`get_member.recommendation_decision` 列出实际参与详情安全判断的条件及 all 结果。`recommendation_context` 仅供知识适用，等级不参与该资格；最近购买存在不等于满足沉睡阈值，详情资格也不等于完整的主条件圈选资格。具体待核事项由 `follow_up_requirements` 根据实际未知字段列出：来源注册门店／未决身份归老周，渠道范围归小林；已核实身份不因 POS 注册门店未知而降为待核。

最终响应的会员事实 `summary` 及圈选建议 `suggestion` 若有 `const`，由当轮结构化结果确定，模型须按原值提交。说明分别表达当前筛选的候选、待核、阻断、分页及注册关系未知的范围；`coverage_complete` 只表示最近有效购买判断窗口的覆盖，未决身份来源为空集不能证明没有财务隔离记录，未执行的财务隔离核查保持未判断。待补证提醒只列 `follow_up_requirements` 的实际 topic／source_ids／owner，不把角色的一般分工增加为当前待办。原工具结果和源字段仍可读取；程序不对旧输出做字符串删除或改写。指标问数的说明保持原链路。

最终响应出现 `critical_facts` 时，须按当前工具给出的卡语义／决定依据完整提交；程序检查其值与当轮工具相同。`validation_passed` 与兼容代码 `GROUNDED` 的 `validation_scope` 只覆盖当前证据引用、结果状态／名单集合、建议政策／知识适用及结构化关键事实，不检查所有自由文字事实，也不表示业务验收。仍需逐条核对最终说明的原文与源记录。checker 的结构／运行自检范围保持，不能替代这一步。

## 六、D 组变更、复跑与重定位

`ontology.yaml` 是框架自动生成的描述，不能单凭导出文本证明业务定义生效。D 组在隔离的代码副本中调整一项有依据的属性冲突呈现或关系处理，先写独立预期，再重新 prepare、bind、init、直接查询；比对原始来源、金额和未涉及的能力，验证后保留原正式版本。

准备目录可以整体复制或移动：圈选、会员查询和知识检索读取的都是复制后目录里的数据库、状态和知识索引，不再回到原目录。复制或移动后用新的 home 重新 bind 并 init。复制只是搬动原运行的结果，不等于复跑：`state/manifest.json` 仍记下原始数据目录的本机路径，作为来源记录。助教或自己复跑时，以提交的代码及有效库、对应哈希的公开数据和 W04 c3 清洗结果，在新的工作根目录填写 prepare 请求，再生成新的准备目录、bind 到新的 home、init 后调用。原状态／证据用于对照，旧 home、数据库缓存及虚拟环境不作为可移植输入；不要修改原状态的哈希假装已复跑。统一 ID 的编码可以不同，验收按来源账户集合及行为核对；公开 checker 比较本次提交与本次准备结果的一致性，不比较教师 ID。

## 七、已做过上一版 `.13` 时怎样迁移

LinkML 迁移时，本工程相对 `.13` 只增加了固定的模型底座及有限的提交补充，业务规则、四个工具、指标与知识机制保持，`prepare.json`、`bind.json` 的字段不变，`export.json` 增加 `customer_code` 和 `binding` 两个字段。此后圈选又升级两次：`20261013.2` 起圈选可以更换条件，不再只能按沉睡条件；`20261014.2` 增加会员等级、注册日期、多家注册门店和同一指标的两期对比四类条件。

把自己完成的三个客户函数复制到新工程，填写 YAML；保留原模型文档和前序指标库；新建准备目录和 home，不复制旧的运行目录。按原 A～E 核查，同题的失败记录留存。已有的 `.13` 交付保留，不覆盖。完整的接续要求见材料包《输入与工程说明》的「已做过 `.13` 时怎样接续」。

已经在 `20261012.1`、`20261013.2` 或本版较早的封包（文件名带 `-r1`、`-r2`）上完成的工作可以直接接到本版：客户函数、YAML 和各请求文件不需要修改，原圈选请求结果不变，新增的条件都是可选字段。平台代码有变化，原 home 的绑定会拒绝调用，需要用本版工程重新 bind 到一个新的 home 并 init；原准备目录可以沿用，不必重新 prepare；前提是自己的准备输入（客户函数、YAML、业务模型、指标库、W04 清洗结果、数据）都没有改，任何一项改过，仍从第 1 步重做。

## 八、本周的范围

课程已明确本周交付已核实范围及未决影响；未决身份、导出外历史及 POS 注册关系仍需业务补证，不能外推精确自然人数。访谈入口、账号与窗口按课程通知取得，不在本工程内。本工程是课程材料，不代表客户验收。
