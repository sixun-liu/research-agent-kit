# 训练效率采集

效率证据用于回答墙钟、吞吐和资源瓶颈问题，不参与模型方法的 scientific verdict。该能力是可选模块；
项目显式采用后，正式训练和长跑可以默认轻量开启，秒级 smoke 默认关闭。

## 不干预契约

`researchctl efficiency` 是 attach-only 观察器：

1. 只接受已经运行的 trainer PID，不接受或启动 trainer 命令；
2. 不向 trainer 或其子进程发送信号，不控制其退出和 return code；
3. 不修改训练代码、配置、环境变量、优先级、checkpoint 或 run 信标；
4. 只写新建的 `<run>/efficiency/`，不写 trainer 日志和 metrics；
5. monitor 失败、停止或缺少 GPU 字段不能改变 trainer 状态、实验完成门或科学裁决；
6. 默认每 5 秒采样，不递归扫描 run、dataset 或 artifact 目录；两次采样间只做 0.5 秒一次的 PID
   identity/liveness 检查，以便 trainer 结束后及时自行收尾，不增加 `nvidia-smi` 查询频率。

runner 可以在 trainer 已成功启动后另行启动 monitor，但必须把两者当作独立进程。停止 monitor 不能
成为停止 trainer 的手段；正式 run 的生命周期仍由项目 runner、信标和 GPU 进程审计负责。

## 使用

先按项目契约启动 trainer 并取得稳定 PID，再运行：

```bash
researchctl efficiency \
  --pid <trainer-pid> \
  --label <run-tag> \
  --output-dir <run>/efficiency \
  --interval-s 5
```

依赖为可选的 `psutil` 和系统 `nvidia-smi`。没有可靠 GPU 查询时相应字段保持空值，monitor 继续记录
CPU/RSS；PID 在启动前不存在时 monitor 拒绝创建伪记录。目标 PID 重用通过 process create time 防护。

输出：

```text
<run>/efficiency/
├── monitor_start.json
├── resource_samples.csv
├── efficiency_summary.json
└── monitor.log
```

原始 CSV 每行 flush，摘要由原始采样机械生成。monitor 只能观测附着后的窗口，因此使用
`observed_wall_s`，不能冒充 trainer 完整墙钟；target return code 也固定为 `null`。

## 指标语义

- `gpu_compute_util_pct`：整卡计算利用率，并发时不能无依据分摊到单个 PID；
- `gpu_memory_controller_util_pct`：显存控制器活动，不是显存占用比例；
- `gpu_memory_used_mib`：指定 GPU 的整卡已分配显存；
- `process_gpu_memory_mib`：target 进程树在 compute-app 查询中的显存和；
- `process_cpu_pct`：进程树跨核 CPU 百分比，100% 约等于一个逻辑核；
- `process_rss_gib`：进程树 RSS 之和，可能包含共享页重复计数；
- `phase`：没有 trainer 显式事件时保持 `unlabeled`，禁止事后猜测冒充正式 phase。

JAX 编译、warmup 和稳态必须分开解释。整卡显存分配不等于活跃张量真实峰值，GPU 利用率高低也
不构成复现成功或方法优劣的门槛。

## 开启策略

| 场景 | 默认 |
|---|---|
| 环境安装、秒级 smoke | 关闭 |
| 分钟级 pilot | 建议开启 |
| 正式复现、消融和长跑 | 项目采用后开启 |
| 精确推理 latency/throughput | 使用单独 benchmark 协议 |

首次采用前用同一 workload 做 sidecar off/on 配对，比较墙钟和训练进度。没有配对证据时不得声称
监控开销低于某个百分比。回滚只需不启动 monitor；trainer、registry 和历史 run 均不迁移。
