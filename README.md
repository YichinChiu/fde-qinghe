# W05 学员工程

工程版本 `w05-linkml-candidate-20261014.2`（2026-10-14）。相对 `20261013.2`，圈选新增四类可选条件：会员等级、注册日期、一次多家注册门店、同一指标的两期对比（下降或上升）；其余表达不了的条件仍由 `unsupported_conditions` 申报并拒绝出名单，申报了就整条请求按 `CONDITION_NOT_SUPPORTED` 拒绝，其余条件字段可以留空，但 `reference_date`、`start`、`end` 仍然必填。原请求仍然有效，结果不变。3 个客户函数、YAML 模板、依赖锁、数据和业务规则保持。

先读 [docs/w05/README.md](docs/w05/README.md)，再读 [docs/w05/手工模型说明.md](docs/w05/手工模型说明.md)。你要完成 `customer/w05/solution.py` 里的 3 个客户函数，并填写同目录 `member.linkml.yaml` 里三个类的字段／关系列表，使用自己的 W03 指标库和 W04 c3 清洗结果。

本包不含青禾客户答案、教师参考实现、访谈配置、模型凭据或运行状态。作业要求以材料包的《作业任务书》为准。
