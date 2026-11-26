# W05 模型模板

member.template.yaml 是课程提供的技术骨架；三个 classes.slots 列表由学员按业务模型填写，其余固定配置已经给出。它带 TODO，不能直接作为完成结果。手工路径见 docs/w05/手工模型说明.md。

prepare／bind／export 的原 JSON 参数保持；export 新增 customer_code 与 binding 两个参数（实际代码文件和本次 member-binding.json），自动导出客户源、代码、依赖锁和模型构建／绑定证明。所有相对路径以执行命令的工作目录为准，进入新的工程目录后运行；不自动解析请求文件所在目录。
