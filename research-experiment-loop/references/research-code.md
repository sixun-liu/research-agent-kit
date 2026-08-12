# 研究代码规范

本规范管理实验脚本、分析、评测和 runtime 修改。它补充实验 provenance，不取代项目既有语言、
框架或上游代码风格。目标是避免代码错误改变研究结论，而不是把短期研究脚本工程化成产品。

## 目录

1. 风险分级
2. 共同行为
3. 分级验证
4. 脚本职责与命名
5. 配置与统一检查入口
6. 提交与冻结

## 1. 风险分级

按代码能支持的最强结论定级；一个改动跨级时使用最高等级。

| 等级 | 典型代码 | 最低目标 |
|---|---|---|
| `low` | 展示、打包、迁移、管理和一次性辅助脚本 | 可运行、可追溯、不静默覆盖 |
| `analysis` | 指标聚合、统计检验、曲线、checkpoint 评测、协议恢复 | 数值口径和边界条件可独立验证 |
| `runtime` | 训练、环境、wrapper、模型、loss、梯度和算法开关 | 行为变化可定位，正式算力前有机制锚点 |

不要按文件长度定级。十行统计窗口代码可能是 `analysis`；数百行纯展示代码仍可为 `low`。

## 2. 共同行为

所有等级遵守：

- 先读项目 `AGENTS.md`、相邻测试和现有入口，优先沿用作者或项目模式；
- 代码、配置、分析和正式协议变化进入 Git；run、checkpoint 和大产物留在 artifact store；
- 不静默覆盖已有输出。默认拒绝，或要求显式 `--overwrite`；正式产物优先新建唯一目录；
- 输入、输出和失败条件显式。缺失字段、空集合和非有限值不能悄悄降级为零；
- 预算、窗口、频率、容量和 seed 名称带单位，避免裸 `steps`、`frames`、`size`、`ratio`；
- 只在非自明处写短注释，不把文档叙述复制成代码注释；
- 修改前明确行为是否改变。机械重构与行为改变分开提交。

## 3. 分级验证

### `low`

最低执行：Python/Shell 语法、`git diff --check` 和一次真实小输入运行。面向证据的派生物还要保存
来源路径、选择策略、生成 commit 和 hash。媒体或图表做非空、尺寸、动态性或像素检查，并肉眼抽验。

### `analysis`

在 `low` 基础上：

1. 用固定小 fixture 验证已知输出，覆盖空、部分、非有限和末端窗口；
2. 对输入 schema、单位、窗口边界、聚合权重、seed/repetition 和 missing policy 做断言；
3. headline 数字至少有一种独立复算，不能由同一个 helper 自证；
4. 训练曲线与独立评测、raw 与 clipped reward、agent/env/emulator steps 等不同口径不得混合；
5. 如果修复改变旧结果，保留旧 artifact，生成新 artifact 并记录 supersession 或差异。

### `runtime`

在 `analysis` 基础上：

1. 先建立 behavior anchor：固定输入、seed、短 trajectory、loss/gradient 或 checkpoint parity；
2. compatibility、diagnostic 和算法开关默认关闭，并进入 expanded config 和 freeze；
3. 结构重构先证明 parity，再单独提交行为改变；
4. 按 existing artifact -> offline probe -> 最小 smoke -> pilot -> formal 逐级验证；
5. smoke 必须检查预期动作和完成正向信号，不能只以进程退出码为成功；
6. runtime 变化后使用新 commit 和新 freeze，不让旧实验追溯引用新代码。

测试强度按结论风险而不是覆盖率数字决定。对作者大型 runtime 不要求全仓格式化或补齐全量类型标注；
只测试本次触及的行为边界，避免无关 metadata churn。

## 4. 脚本职责与命名

一个稳定脚本只承担一个主要职责：

| 前缀 | 职责 | 不应负责 |
|---|---|---|
| `run_*` | 启动、信标、资源门和退出码 | 科学裁决 |
| `evaluate_*` | 固定 checkpoint 的环境评测 | 训练或选择 best-of-N |
| `analyze_*` | 从冻结输入计算表和图 | 修改原始 run |
| `verify_*` | 完整性、schema、hash 和协议断言 | 解释结果 |
| `build_*` | 日报、展示和传输派生物 | 改写 canonical evidence |
| `check_*` | 环境或依赖的便宜探针 | 形成性能结论 |

重复两次以上且错误代价明显的逻辑再提取 helper；只为减少几行重复不引入抽象。实验专用脚本可保留
`EXP-####` 语义，跨项目工具才提升到 kit。

## 5. 配置与统一检查入口

从项目 Git 根运行：

```bash
researchctl code --risk-level low
researchctl code --risk-level analysis --strict
researchctl code --risk-level runtime --strict
```

内置检查只做可确定事项：所有已跟踪和未忽略未跟踪 Python 的内存语法编译、Shell 的 `bash -n`、
staged/unstaged whitespace。内置部分只读且不生成 `__pycache__`；它不声称证明统计口径或算法行为。

项目可选配置 `research/code_quality.yaml`：

```yaml
schema_version: 1
risk_level: analysis
commands:
  - name: focused-tests
    command: [python, -m, unittest, discover, -s, tests]
    risk_levels: [analysis, runtime]
    timeout_seconds: 180
  - name: runtime-smoke
    command: [bash, scripts/run_smoke.sh, --check-only]
    risk_levels: [runtime]
    timeout_seconds: 300
```

`command` 必须是 argv 列表，不经过 shell 展开。配置本身是显式的项目选择，自定义测试仍可能按其
自身行为生成 cache 或临时文件；不要把训练、联网下载或长 benchmark 放进默认 code check。没有
配置时仍可运行内置检查；`analysis/runtime` 会提示缺少行为验证命令。只读审计或调试时可用
`--skip-project-commands`，但 strict gate 不应跳过。

## 6. 提交与冻结

代码提交或交接至少能回答五项：

1. **Purpose**：修复或实现什么；
2. **Behavior**：是否改变算法、指标、协议或输出 schema；
3. **Validation**：实际运行了哪些命令和 fixture；
4. **Research impact**：影响哪些 experiment、artifact 或后续 freeze；
5. **Rollback**：默认关闭开关、前一 commit 或旧 artifact 在哪里。

这五项可写在 PR、commit body、DEVLOG protocol 事件或实验卡中，不要求重复写四份。正式
`formal/replication` 在 freeze 前运行匹配风险等级的 code check；冻结后不得为“顺手修复”修改同一
证据链代码，先结案或新建实验边界。
