# 用户进展确认工作流反馈

## 事实

长时间自主实验会连续产生多项数值、机制和视觉结论。现有
`human_visual_confirmation` 只能表达用户是否亲眼看图，不能表达用户是否已经知道一项纯数值或
机制进展。JOFD-SLAM 已出现“registry 中有大量结果，但用户需要逐项询问才知道”的重复摩擦；同时
后续 human-review event 不能消解 closure checklist 的旧 pending warning。

## 改动

- 新实验和新 closure 增加向后兼容的可选字段 `user_acknowledgement`；
- 增加 append-only `researchctl ack` 命令；
- `status` 单独报告 pending result acknowledgements；
- 视觉确认仍由 `human_visual_confirmation` 独立表达；
- audit 使用 latest visual state 消解已经完成的 closure human-review pending。

## 保持不变

- 不改变 verdict、decision、promotion、provenance 或证据权限；
- 不追溯要求旧实验迁移；缺少新字段的历史记录保持可读；
- pending acknowledgement 不阻塞运行或自动改变科研决策；
- agent 不得自行把用户状态设为 confirmed。

## 风险与回滚

风险为 medium：增加可选字段、命令和审计行为，但不改变已有 schema 的必填项。回滚时删除命令和
展示逻辑即可；append-only acknowledgement event 会作为未知非破坏事件保留，旧工具仍可读取。

## 验收

1. 结果确认与视觉确认可独立推进；
2. `status` 能列出新结案的 pending acknowledgement；
3. `ack` 只接受 terminal experiment，追加事件而不改 closure；
4. 后续视觉确认能消解旧 closure pending warning；
5. 全量 lifecycle tests、安装检查和一个真实项目 dogfood 通过。
