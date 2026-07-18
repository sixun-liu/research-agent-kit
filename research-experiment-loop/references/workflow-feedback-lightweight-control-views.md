# Workflow Feedback: Lightweight Control Views

## 事实

- JOFD-SLAM 的单次正式结案曾同时改写 registry、CURRENT_STATE、TODO、DEVLOG、scoreboard、finding
  和 LATEST，文档操作接近实验本身成本。
- 热 `DEVLOG.md` 超过 14,000 行，`RESULTS_SCOREBOARD.md` 超过 4,000 行，已经不再适合作为一分钟
  恢复入口。
- 纯数值或代码归因实验也会创建 review placeholder，累积大量不需要肉眼判断的 pending review。
- `set_project_stage.py` 会重新冻结 stage/baseline；只改变当前问题时使用它过重，并可能在多仓项目中
  选错 primary repository role。
- `worst-10` 在实际项目里同时被用于 top-10 单帧和连续十帧窗口，名称不足以支撑可靠解释。

## 改动

1. 增加向后兼容的 `researchctl focus`，只改 `primary_problem` / `active_candidate`；active experiment
   时拒绝执行，不改变 stage、baseline 或 repository snapshots。
2. `researchctl new` 增加 `--review-policy required|not_required`，默认仍为 `required`；纯数值卡显式
   使用 `not_required` 时不创建 review 目录，视觉确认初始为 `not_required`。
3. 增加 `researchctl rotate-devlog`：只在无 active experiment、当前 DEVLOG tracked-clean 且超过阈值
   时轮转；新热文档保留旧卷文件名、hash 与索引。
4. 控制文档采用三层默认路径：每卡机器 registry；按需人工 review；只在决策/阶段边界更新热文档。
5. tail 指标强制使用 `top-k frame RMSE` 与 `worst contiguous-k frame RMSE` 两个不同名称。
6. 多仓 dogfood 发现 artifact 曾记录 canonical runtime commit，而非 experiment freeze 的 analysis
   commit；注册器改为优先绑定最近的 `provenance_freeze` event，并保留其 event ID。
7. 第二轮 dogfood 显示离线 analyzer 在 synthetic parity 尚未测试时过早 freeze，产生一张纯
   instrumentation-invalid replacement。采用 Workbench -> Probe -> Formal 三级模式，代码/schema/
   known-answer 调试不再消耗 EXP ID。

## 不变项

- 不改变历史 registry、closure、verdict 或人工确认状态。
- formal/replication 的 provenance、action/completion gate 和 claim 权限不变。
- 默认 review 行为保持兼容；项目必须显式选择轻量卡。
- DEVLOG archive 不删除内容，不移动 runtime、run、artifact 或 dataset。

## 风险与回滚

风险为 medium：新增可选命令/字段，但不改变默认语义。回滚只需停止使用新增命令；历史项目仍可由
旧版本读取新增 experiment 字段。验收要求 lifecycle tests、Git diff check，以及至少一个无 active
experiment 的项目 dogfood。
