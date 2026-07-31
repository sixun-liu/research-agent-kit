# 无人值守与再规划契约

这份契约解决两个不同问题：研究分支关闭后如何继续发现路线，以及用户明确离开后如何避免服务器在
真正终止状态下空转。它不猜测用户是否在线，也不把科研内容交给自动调度器决定。

## 1. 三层终止语义

1. **实验停止门**：只关闭当前候选或实验卡。负结果、route closed 和 instrumentation fault 都不自动
   构成 Goal blocked。
2. **再规划中断**：当前分支没有合法下一步时，暂停 GPU 队列并重新综合证据、产生和筛选新路线。
3. **Goal 终止**：只有阶段成果已经完成，或连续再规划仍无法在授权边界内产生可判别候选时，才是
   `complete/blocked`。

Goal 应写“成果 + 硬约束 + 自主授权范围”，PLAN 保存路线与阶段门，实验卡保存单个公式、arm 数和
停止条件。不要把“只允许一个 shrinkage”之类的单分支预算写成全局 Goal 的唯一后路。

## 2. 再规划中断

以下任一情况触发再规划，而不是直接 blocked：

- 一个承重候选命中预注册停止门，且没有现成下一卡；
- 同一假说族连续负例或一个高作用量反例否定当前公式族；
- wall/compute 超过项目预算但主要不确定性没有下降；
- 新结果与既有机制、视觉证据或跨宿主行为矛盾；
- 当前局部搜索空间已经耗尽。

一次再规划执行固定的短循环：

1. 冻结事实：baseline、正例、反例、第一分叉、失败轴、禁止输入和成本余额。
2. 判断问题属于 signal、calibration、alignment、consumer、closed-loop feedback、host adaptation、
   instrumentation 还是 policy boundary。
3. 调用适合的认知动作：`REFLECT` 查共同漏洞，`INTUITION` 做受限数据漫游或跨域类比，
   `BREAKTHROUGH` 提升反直觉强信号，`THEORY/PRACTICE_SYNC` 修复理论实践失衡；必要时使用 Oracle、
   surgical intervention、first-divergence 或 counterfactual replay。
4. 最多保留三条候选。每条必须给出差异化预测、最低成本判别证据、硬约束兼容性和预计成本。
5. 先用现有 artifact、Workbench 和 synthetic known-answer 筛选，只选择一条进入 Probe/Formal。

再规划不是无限 brainstorm 菜单。结果只有三种：选出新路线并 `resumed`；当前授权范围内没有合法候选；
或者确实需要用户改变约束。后两种也必须记录检查过的证据与替代路线。

### 有界直觉中断

当同一局部公式族连续失败、因果结果与原解释矛盾，或现有变量只能继续产生标量门控时，可以在上述
第 3 步调用一次 `INTUITION`。它的目标是更换抽象层级，不是增加搜索宽度。每条候选只写四项：

1. **不变量**：跨正例/反例都必须成立的物理、统计或系统约束；
2. **机制**：该不变量如何作用到 signal、calibration、consumer 或 closed-loop feedback；
3. **可证伪预测**：正例和反例应出现什么不同方向，失败时关闭哪条解释；
4. **最低成本判别**：优先现有 artifact 或 synthetic Workbench，再到 Probe，最后才是 GPU runtime。

一次中断最多保留三条路线，只选择一条发车。候选若只是已关闭公式的改名、需要序列标签/结果后阈值，
或不能给出双向预测，应立即丢弃。直觉输出是待检验假说，不能绕过 provenance、same-state、用户视觉
确认或正式 promotion 门；未过 Workbench 的路线不建 Formal 卡。

## 3. Goal blocked 门

默认至少需要最近两次再规划中断都以 `no_legal_candidate` 或 `needs_user` 结束，才允许把 Goal 标为
blocked。以下情况不满足 blocked：

- 只有一个公式、序列或宿主失败；
- 仍有低成本离线判别、未审计的强异常或已授权 parked lane；
- 只是需要重写 PLAN、改进 instrumentation 或等待当前进程结束；
- agent 没有进行证据复盘和路线生成。

项目可以收紧或放宽重规划次数，但必须在无人值守会话开始前冻结，不能看到结果后修改。

## 4. 显式无人值守

不能根据“用户一段时间没有发消息”推断离开。只有用户明确表示睡觉、离开或全权交付，并由 agent
执行 `arm` 后，关机策略才生效：

```bash
researchctl unattended arm \
  --goal-scope "完成当前阶段统一候选与安全验证" \
  --on-terminal shutdown \
  --fallback "再规划中断" \
  --fallback "离线证据审计" \
  --grace-minutes 3
```

运行态写入项目 `.research-runtime/unattended-session.json`，该目录必须 Git ignored，不进入 formal
provenance，也不替代 Goal、PLAN 或 registry。

分支受阻后记录一次再规划：

```bash
researchctl unattended replan \
  --trigger "当前尺度公式命中负例停止门" \
  --summary "完成反例、第一分叉和已有资产复盘" \
  --evidence EXP-0007 \
  --candidate "full-graph signed influence" \
  --selected "full-graph signed influence" \
  --outcome resumed
```

真正终止前必须确认：没有 active experiment；agent 启动的进程、上传和 exec session 已结束；状态、
artifact 和必要 Git 边界已经落盘。随后执行：

```bash
researchctl unattended terminal \
  --goal-status complete \
  --reason "阶段退出门全部通过" \
  --checkpoint-confirmed \
  --no-active-processes
```

若 Goal blocked，命令还会检查最近的再规划记录。`--on-terminal shutdown` 会调用
`shutdown -h +<grace_minutes>`；测试和演练必须加 `--dry-run`。用户重新发消息或要求继续时，主 agent
首先运行：

```bash
researchctl unattended disarm --reason "user returned"
```

若关机已进入宽限期，`disarm` 同时调用 `shutdown -c`。未显式 arm 时，工具绝不自动关机。

## 5. 安全与回滚

- 外部写入和关机默认关闭；`arm` 默认 `stay_on`，必须显式选择 `shutdown`。
- `terminal` 不会终止活动实验，也不负责猜测系统进程；机器检查和 agent 明确确认缺一不可。
- 当前脚本只在 Goal 已由上层工具裁决后执行终端策略，不读取或改写 Goal 状态。
- 回滚只需 `unattended disarm` 并移除项目级采用规则；历史实验和 registry 不受影响。
- active/frozen 实验继续使用其冻结 workflow，不因本契约更新而追溯改变解释。
