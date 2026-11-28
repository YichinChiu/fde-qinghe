# W06 证据目录说明

全部基于课程虚构数据 `qinghe-w05-v2.0-candidate.2`。最终证据对应策略 `qinghe-member-boundary@0.2`，在 `work/home-final2` 上生成。

| 路径 | 内容 | 生成命令或脚本 |
| --- | --- | --- |
| `tasks/` | 正常任务对照集，10/10 | `tools/w06.py tasks` |
| `matrix/` | 越权矩阵 50 行，含 `--agent`；`行ID.json` 只写 model、log 视图；`agent-requests/` 是经 Agent 时本该发给模型的请求 | `tools/w06.py matrix --agent`，用例 `customer/w06/access_matrix.json` |
| `records/`、`scan.json` | 7 个账号、13 个场景、64 轮发给模型的全部请求（记录型测试替身），以及残留扫描结果 | `tools/w06.py record`、`scan`，场景 `tests/egress_scenarios.json` |
| `cross_user_*.txt`、`session_check.txt` | 缓存两种顺序加单独查询；会话被另一账号续用 | `tests/check_cross_user.py`、`tests/check_session.py` |
| `regression/` | 总部集合与 W05 工程同一请求的结果比较；`w05-*.out.json` 是 W05 工程的输出 | `tests/check_regression.py` |
| `small_sample_distribution.json`、`small_sample_check.json` | 阈值依据；抑制前（总部，原始结果）与抑制后（店长）对比 | `tests/distribution.py`、`tests/check_suppression.py` |
| `before-*.json`、`runs-before/` | 真实模型，脱敏前：`work/home-before`，起始放行策略 | `tools/product.py run` |
| `after-*.json`、`runs-after/` | 真实模型，脱敏后：策略 0.2 | 同上 |
| `normal-requests/` | 误拒绝统计用的 8 个正常问题（策略 0.2） | 同上 |
| `tuning/` | 调优一轮：`pre/` 是根因证据；`pre-v0.1/` 是策略 0.1 时的摘要与运行结果；`N1-after-tuning-home-t1.json` 是调优后的首次验证 | — |

注意：`tasks/`、`before-*.json`、`runs-before/` 是工具原样输出的原始结果或界面视图，含课程虚构的会员姓名、脱敏手机等字段。`after-*` 是登录店长的界面视图，姓名已回填。这些文件按任务书要求保留原输出，只用于课程提交，不外发。发给模型的内容以 `records/` 和 `matrix/` 中的 model 视图为准。

仓库（git）里不放这 14 个含原值的文件，清单见根目录 `.gitignore` 的 W06 段，由 `work/find_names.py` 生成；它们只随 `w06-submit.zip` 提交。
