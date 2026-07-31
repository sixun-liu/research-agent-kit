# Workflow Feedback: Unattended Replanning Contract

## 观察

一个长期自主实验 Goal 把“纯尺度失败后只允许一个 shrinkage”写成全局授权边界。该分支按停止门关闭后，
agent 合法地把 Goal 标为 blocked，但用户已经离开，服务器在终止状态继续开机。现有 scheduler 虽能建议
REFLECT/INTUITION，却没有把“分支受阻 -> 再规划 -> 新路线”定义为 Goal blocked 前的必经过程，也没有
显式无人值守关机契约。

## 改变

- 新增不改变 registry schema 的再规划中断规范；复用现有 scheduler 动作，不新增自动科研裁决。
- 新增默认关闭、Git ignored 的本地无人值守状态和 `researchctl unattended` 命令。
- blocked 终端策略默认要求最近两次再规划均无合法候选。
- shutdown 必须显式 arm，并要求无 active experiment、状态已落盘和无活动进程确认。

## 保持不变

- Goal 状态仍由上层 Goal 工具和用户授权控制；脚本不能读写 Goal。
- scheduler 仍为 advisory，不自动创建实验或修改方法代码。
- experiment registry、verdict、provenance 和历史 evidence authority 不变。

## 风险与回滚

风险等级为 high，因为包含可选 shutdown side effect。安全边界是默认 `stay_on`、显式项目采用、3分钟
宽限、可取消、活动实验检查和 `--dry-run`。回滚为 disarm 会话并移除项目级采用；不需要 registry 迁移。

## 验收

- 单分支失败不能直接通过 blocked terminal gate。
- 两次无合法候选的再规划记录后，blocked dry-run 可以进入 shutdown_scheduled。
- active experiment、缺少 checkpoint 或缺少进程确认均 fail closed。
- complete 不要求无意义的再规划；用户回归可以取消已计划关机。
