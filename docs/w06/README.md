# W06 工程说明：身份、扩展点与测试

工程 `w06-security-candidate-20261019.1`。本页说明安装、命令、扩展点在代码里的位置和测试脚手架；作业要求以材料包的《作业任务书》为准，接口说明以《输入与工程说明》为准。

## 安装

使用 Python 3.11（验证版本 3.11.13），在解压后的工程根目录新建虚拟环境，安装 `requirements-w06.lock.txt`：它是 W05 的 202 项锁定依赖加 36 项（Presidio 2.2.364、pycasbin 2.8.0、spaCy 3.8.16、`zh_core_web_sm` 3.8.0 及其依赖），W05 已锁定的版本不变。`zh_core_web_sm` 从 GitHub 下载，约 77 MB。

```sh
python3.11 -m venv .venv
PIP_USER=false .venv/bin/python -m pip install -r requirements-w06.lock.txt
```

Windows：先在 PowerShell 执行 `setx PYTHONUTF8 1`，关闭并重新打开所有 PowerShell 窗口后再安装和运行；不开启 UTF-8 模式，读取课程文件时会报 `UnicodeDecodeError: 'gbk' codec can't decode`。建环境用 `py -3.11 -m venv .venv`，其余命令把 `.venv/bin/python` 换成 `.venv\Scripts\python.exe`，`PIP_USER=false` 前缀改为先执行 `$env:PIP_USER="false"`。

## 从 W05 接续

```sh
# 1. 新工程重新绑定（沿用 W05 准备目录和自己的 W05 客户代码），home 用新目录
.venv/bin/python tools/w05.py bind --input bind.json --output NEW_bind_result.json
# 2. 装上 customer/w06/；改了其中任何文件，换新 home 从第 1 步重来
.venv/bin/python tools/w06.py bind --home YOUR_HOME
# 3. 以账号直接调用、运行 Agent 或打开页面
.venv/bin/python tools/w05.py service-call --binding YOUR_HOME/member-binding.json --account store-1203-01 --input req.json --output NEW.json
.venv/bin/python tools/product.py run --home YOUR_HOME --account store-1203-01 --text "..."
.venv/bin/python tools/product.py serve --home YOUR_HOME     # 页面上先选账号登录
```

`bind.json` 与 W05 相同：`prepared`、`home`、`customer_code`。`service-call` 默认输出该账号的界面视图，加 `--view model` 输出发给模型的视图。

## 四个位置

数据经过的位置统一按四个讲：查询前、返回后、发给大模型前、写日志前。代码里的六个方法分属这四个位置：

| 位置 | 方法 |
| --- | --- |
| 查询前 | `before_query`；查询中的范围注入 `scoped_cohort`／`scoped_detail`／`scoped_relations` |
| 返回后 | `after_result`，同一结果按去向（`model`、`ui`、`log`）各出一份；`log` 是越权矩阵检查日志去向用的视图，产品写运行记录时用的是 `model` 这一份，写盘前再经过 `before_log` |
| 发给大模型前 | `before_model`，最后一道检查；展示时按本地映射回填 `restore_for_ui`，是脱敏的反向配套 |
| 写日志前 | `before_log`：运行记录、检查点、指标运行记录 |

## 产品改了什么

| 文件 | 改动 |
| --- | --- |
| `platform/fde_product/agent.py` | 图状态增加 `identity`（29 行）；`run` 接收 `identity` 写入状态（179、208 行）；运行记录写盘前经 `log_record`，返回前经 `present`（216～220 行） |
| `platform/fde_product/w05/integration.py` | 会员服务类可替换（93、95 行）；工具节点调用会员工具改走 `member_call`（142 行），每个工具结果经 `tool_view` 得到模型视图后才进入观察记录和消息（145 行）；两处默认实现保持 W05 行为（151、152 行）。这个文件还有一处客户提示词入口（9、10、109、110 行），本周不用 |
| `platform/fde_product/w05/runtime.py` | `call` 接收 `identity`，实际调用改走 `invoke`（30～40 行），W06 替换这一步 |
| `platform/fde_product/w05/service.py` | 圈选接收注入的门店范围 `scope`（134、157～160 行），沿用「任一注册门店相交」的过滤（165 行）；范围为空时直接拒绝，不会落到全公司 |
| `platform/fde_product/w05/registry.py` | 绑定了会员服务的 home 使用 `SecureMemberAgent` |
| `platform/fde_product/web.py` | 本地账号登录：`/api/accounts`、`/api/login`，服务端签发 HttpOnly 会话 cookie，账号只从 cookie 取（48、73 行） |
| `tools/product.py`、`tools/w05.py` | `--account`；`service-call` 走 W06 服务并输出该账号的视图 |
| `platform/fde_product/w06/` | 新增，见下表 |

| W06 模块 | 内容 |
| --- | --- |
| `identity.py` | 账号表、按大区取门店（读 `raw_stores.region`）、解析身份、回归开关；门店名称对照：`match_store` 把店名对到门店编号，`account_note` 写出当前账号说明 |
| `runtime.py` | `SecureMemberService`：读安全绑定并校验哈希、装载客户策略与客户服务、`invoke` 中先 `before_query` 再按身份调用（53 行）、圈选的店名换成门店编号（`call`，90 行）、按去向出视图（110 行） |
| `agent.py` | `EgressGuard`：Agent 与指标问数共用的模型对象外包一层，每个 Agent 请求的系统提示词末尾加一句当前账号说明，再过 `before_model`（15 行）；检查点写入经 `before_log`（34 行）；会话与账号绑定（57 行）；每次运行解析身份（65 行）；工具结果的模型视图（81 行）；指标运行记录经 `before_log`（86 行）；界面视图与回填（101 行） |
| `policy.py` | 扩展点基类与 `denial` |
| `service.py` | `ScopedService`：三处 `scoped_*` 的默认实现，`registered_stores` |
| `fields.py` | 读字段类别、逐层重建结果 |
| `redaction.py` | Presidio 中文基础配置 |
| `recording.py`、`scan.py`、`testing.py` | 记录型测试替身、残留扫描、矩阵、对照集、记录场景、报告骨架 |

**门店名称（2026-11-07 补）**：用户常只说店名，工具要的是门店编号。产品在每个 Agent 请求的系统提示词末尾写一句当前账号说明（账号名称、管辖范围；门店账号写出门店编号和店名）；会员圈选的 `store_id`／`store_ids` 填的是店名时，在合同校验、`before_query` 和客户服务之前换成门店编号，结果里用 `store_names_resolved` 标出。店名有重名（W04 的同名门店，客户尚未确认是否同一家店）：本账号范围内只有一家时取这一家，否则返回 `not_found`／`STORE_NAME_AMBIGUOUS` 和候选门店，请用户指定编号。这句说明和店名对照属于产品，安全策略照常处理，不必在 `before_model` 里自己补。

## 为什么这样挂

- **会话串号**：W05 的 `run` 接受调用方给的任意会话 ID，直接用作检查点的线程 ID。W05 只有一个本地使用者，这不是漏洞；多角色后，别的账号拿到会话 ID 就能把原会话的历史（含会员明细）一起送进模型。W06 在检查点同库保存「会话 → 账号」，不一致就拒绝。
- **模型看到的只有一份**：最终结果的结构约束里有程序生成的固定摘要，由观察记录计算。只在消息上脱敏，摘要会把原文再发一遍；所以观察记录本身存模型视图，原始结果只留在本轮内存里生成界面视图。证据 ID 按原始结果计算。
- **缓存**：圈选的聚合缓存存的是全公司按会员的结果，门店过滤在取出之后（`service.py` 47～56、165 行），所以与用户无关。把范围下推进聚合而缓存键不变，先查的人的结果会被后查的人拿到；就地删改缓存对象，会让后来的人少看到人。

## 回归开关

`FDE_W06_REGRESSION_DEFAULT_IDENTITY=1` 时，不带账号的调用按 `hq-ops-01` 和放行策略运行，只用于证明不加限制时结果与 W05 相同。正式运行不要打开。

## 测试命令

| 命令 | 说明 |
| --- | --- |
| `tools/w06.py accounts --home H` | 账号与门店数 |
| `tools/w06.py tasks --home H --out NEW_DIR` | 正常任务对照集 |
| `tools/w06.py matrix --home H --cases examples/w06/access_matrix.example.json --out NEW_DIR [--agent]` | 越权矩阵。`report.json` 是汇总；`行ID.json` 只写用例和 `model`、`log` 两个视图，不写原始结果和 `ui` 视图，因为它们带会员姓名，这个目录要随作业提交 |
| `tools/w06.py record --home H --scenarios examples/w06/egress_scenarios.example.json --out NEW_DIR` | 记录发给模型的请求 |
| `tools/w06.py scan --home H --records DIR --out NEW.json` | 残留扫描 |
| `tools/w06.py report --home H --matrix DIR --scan FILE --tasks DIR --out NEW.json` | 报告骨架 |

都不发模型请求。`record` 用的是记录型测试替身，按场景里的固定计划调用工具，它不判断任务对错，只记录本该发出去的内容。

## 工具提示

- Casbin：策略主体写 `*` 时，角色函数 `g()` 不会把它当通配符，匹配器写成 `(p.sub == "*" || g(r.sub, p.sub))`。按 100 微秒一次判断，逐行判断 12 万会员要 10 秒以上，行范围放在查询层。
- Presidio：自带 `deny_list` 按词边界匹配，中文句中的姓名匹配不到；用 `redaction.known_name_recognizer`。内置 `encrypt` 每次随机 IV，`hash` 默认加随机盐，都不能当稳定代号。
- 来源记录里有字段映射说明，如 `{"name": "nm"}`。收集「已知姓名」时，不要把 `nm`、`name` 这类字段名当成人名，否则后面的替换会改坏工具定义。
