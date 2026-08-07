# 工作流模块索引

本页帮助人和 agent 按任务加载规则。工作流只有一套核心生命周期；reference 是按需展开的说明，
不是并行的 stage、registry 或检查链。项目级 `AGENTS.md` 始终优先。

## 默认路径

普通实验循环只需要：

```text
AGENTS.md -> researchctl status/next -> new/freeze -> observe/artifact -> close/audit
```

先从 `researchctl` 恢复机器状态，再按下表选择当前任务直接相关的 reference。一次普通任务通常读取
一到两个文件即可；不要因为相邻模块存在就预加载全部文档。

## 核心生命周期

| Reference | 什么时候读 | 什么时候不用读 | 主要作用 |
|---|---|---|---|
| [research-cycle.md](research-cycle.md) | 启动、恢复或结案实验，尤其是长时间自主运行 | 只查询一个已有事实 | 展开一次可审计实验循环 |
| [stage-and-lifecycle.md](stage-and-lifecycle.md) | 初始化项目、改变 stage/baseline 或修复生命周期 | stage 和 active cycle 均未变化 | 约束项目阶段与实验状态转换 |
| [evidence-and-verdicts.md](evidence-and-verdicts.md) | 做强正/负结论、promotion 或解释异常结果 | 只做安装 smoke | 约束证据组合、尾部分析和裁决权限 |

## 论文与调研

| Reference | 什么时候读 | 什么时候不用读 | 主要作用 |
|---|---|---|---|
| [paper-reproduction.md](paper-reproduction.md) | 恢复论文协议、代码谱系和目标图表 | 已冻结基线后的普通重复 run | 从理解进入可验收复现 |
| [literature-workflow.md](literature-workflow.md) | 检索、筛选、抽取或提升文献主张 | 运行已冻结代码 | 管理来源、锚点和稳定文献快照 |
| [gpf-research-implementation-adapter.md](gpf-research-implementation-adapter.md) | 接收或迁移 Claude GPF 调研产物 | 没有 GPF 输入 | 单向适配外部调研流程，不引入第二套状态机 |

## 工作区与治理

| Reference | 什么时候读 | 什么时候不用读 | 主要作用 |
|---|---|---|---|
| [project-contract.md](project-contract.md) | 初始化 control repo、多仓绑定、review 或 subagent 分工 | 单仓内部小修改 | 定义项目、registry 和协作边界 |
| [git-and-naming.md](git-and-naming.md) | 建仓、建分支、freeze、merge、tag 或命名新实验 | 读取日志或结果 | 保证版本和标识符可恢复 |
| [workspace-layout.md](workspace-layout.md) | 创建、移动、归档或审计目录 | 文件路径没有变化 | 约束 canonical、staging、archive 和工作区入口 |
| [control-docs.md](control-docs.md) | 创建或整理 PLAN/TODO/DEVLOG/日报 | 只追加机器 registry 事件 | 降低 Markdown 维护负担并保持人读入口 |
| [workflow-evolution.md](workflow-evolution.md) | 修改、发布或采用 research-agent-kit | 修改具体论文项目代码 | 管理工作流分支、测试、dogfood、版本和回滚 |

## 可选工具

| Reference | 什么时候读 | 什么时候不用读 | 主要作用 |
|---|---|---|---|
| [research-scheduler.md](research-scheduler.md) | 长 run、跨 cycle 停滞、路线竞争或 review debt | 单次短实验按计划结束 | 给出只读中断建议，不自动启动实验 |
| [method-patterns.md](method-patterns.md) | 需要设计 oracle、fault injection、replay 或 canary | 已有明确且充分的判别实验 | 复用诊断和机制实验模式 |
| [efficiency-instrumentation.md](efficiency-instrumentation.md) | 需要记录训练墙钟、资源利用和瓶颈 | 秒级 smoke 或精确推理 benchmark | attach-only 采集资源时序，不干预 trainer |

后续可选能力应继续放在这一层。新增模块不能自动成为所有项目的完成门，也不能要求普通任务填写
与当前问题无关的字段。

## 命令入口

人和 agent 日常只需记住 `researchctl`：

```text
researchctl status|next|audit|hygiene|docs
researchctl new|freeze|checkpoint|observe|artifact|close
researchctl stage|schedule|task|claim|reconcile|relocate
researchctl efficiency --pid <trainer-pid> --output-dir <run>/efficiency
```

使用 `researchctl --help` 查看分组，使用 `researchctl help <command>` 查看参数。底层脚本是实现细节，
只有调试 kit 本身时才直接调用。
