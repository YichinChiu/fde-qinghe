# W04 客户代码入口

在 `solution.py` 实现剖析、适配和对账，在 `test_solution.py` 写自己的测试。空白入口会明确失败。命令和数据形状见 `contracts/w04/README.md`，同接口完整例题见 `examples/w04/wutong/`。

用 `tools/w04.py init --workspace <新工作目录>` 初始化代码及四份文档模板。将 W03 的 `docs/w03/business_model.md` 复制到新工作目录的 `docs/w04/business_model.md`；checkpoint 起步使用其中的 `w03-reference/business_model.md`。保留 W03 原版，按证据修改 W04 副本，并在 `model_changes.md` 记录核对结果与修订依据，再核对模型与指标是否一致。初始化不会覆盖工作目录中已有的文档。

字段含义、清洗判断、映射和覆盖说明属于客户层。原文件只读保留，输出进入新目录。自建路线可自行实现命令，但提交同样格式的 CSV、报告和源码；教师核验需能在指定输入目录上重跑。
