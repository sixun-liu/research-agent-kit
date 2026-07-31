# Workflow Feedback: Bounded Intuition Interrupt

## 观察

在 DROID-X 的统一 reliability 探索中，多个 pointwise normalization、information-mass 和
consumer agreement 候选被同状态因果证据依次否定。现有工作流会建议 `INTUITION`，但没有约束其
最小输出，容易在“继续微调公式”和“无限 brainstorm”之间摆动。

## 改变

- 在分支再规划中把直觉限定为四项输出：不变量、机制、可证伪预测、最低成本判别；
- 一次最多保留三条路线，只允许一条进入后续 evidence ladder；
- 已关闭公式的改名、序列规则和结果后阈值不算新路线；
- Workbench 未过门时不创建 Formal 卡。

## 保持不变

- 不改变 registry schema、实验 lifecycle、verdict、provenance 或无人值守权限；
- scheduler 仍为 advisory，直觉不能自动改代码或发车；
- 正负结果继续使用相同证据门和 same-state 要求。

## 风险与回滚

风险等级为 low：这是认知动作的文档澄清，没有新增状态或外部副作用。若四项模板造成负担，可回滚
本提交；历史 experiment、task 和 unattended session 均不受影响。

## 验收

- 局部公式族失败后能形成至多三条有双向预测的路线；
- 至少一条路线可被 existing-artifact/synthetic Workbench 直接判死或晋级；
- 未通过低成本门的直觉不会生成 Formal 实验或 GPU 队列。
