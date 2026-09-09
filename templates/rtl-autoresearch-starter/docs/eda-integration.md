# 接入 VCS / DC / 形式验证 / 真实 PPA

本文件是适配合同，不是已在商业 EDA 环境验证的驱动脚本。
不要把 demo 直接作为 IP 或芯片的 signoff 流程。

## 评估器接口

可信 `evaluator_command` 是 argv 数组，不经过 shell。支持的占位符为
`{python}`、`{root}`、`{candidate}`、`{out}`、`{timeout}`。
评估器在全新 `{out}` 下产生 `report.json`。评估流程执行成功可退出 0，
设计不通过写在 checks 中；脚本自身无法执行可非零退出。两者都不能获得 KEEP。

```json
{
  "schema_version": 1,
  "rtl_sha256": "被验收的 rtl/dut.v 原始 UTF-8 字节 SHA-256",
  "checks": {
    "simulation": "PASS",
    "equivalence": "PASS",
    "sta": "PASS",
    "power": "PASS"
  },
  "context": {
    "flow_revision": "由工程师固定的流程版本",
    "tool_versions": "记录实际版本",
    "library_and_sdc_hashes": "固定工艺库与约束的哈希集合",
    "required_scenarios": ["完整的验收场景列表"],
    "activity_workload_hash": "固定工作负载或活动数据来源",
    "units": {"area_um2": "um^2", "worst_slack_ns": "ns", "power_mw": "mW"},
    "stage": "明确综合估计或布局布线后签核"
  },
  "metrics": {"area_um2": 1200.0, "worst_slack_ns": 0.03, "power_mw": 1.2}
}
```

上面所有数字都是接口示例，不是实际测量。对应 config 可由工程师设置
`objective = area_um2`，limits 中对面积/功耗设 max，对最差 slack 设 min=0，
required_checks 中列出必须通过的项目。具体阈值不能照抄，应来自产品规格。
缺失任何必需指标、场景没有跑全、约束未覆盖、单位不确定时必须 FAIL/UNKNOWN。
不要把空报告、N/A、形式验证超时、求解 unknown 转成 0 或 PASS。

## 可信流程应完成的工作

VCS 编译与运行要分别校验退出码；参考模型和 scoreboard 由工程师维护，
确认回归用例清单、seed、覆盖目标及结束标记，不能只 grep 任意 PASS 字符串。
先验证再跑昂贵实现。不要让候选 RTL 接管 testbench、filelist 或结果解析脚本。

等价检查应明确参考版本、参数组合、初始状态与复位假设。流水线或延迟变化不一定
能直接按周期等价，应在批准的接口契约下重新建模。本 demo 的组合 SAT 不能替代
时序等价、CDC/RDC、UPF/低功耗验证或异常场景验证。

DC 和后续实现应固定 library、corner、SDC、负载、驱动、活动工作负载与工具设置。
不得允许模型自动放松时钟、增加 false path/multicycle path、缩短数据位宽或降低吞吐。
记录 check_design、check_timing、未约束路径及所有必需场景的完成状态。
功耗报告中的 W/mW、面积单位、动态/漏电组成都必须正确解析。
综合估计不等于布局布线后结果；决定进入哪个阶段的候选由分层验收规则控制。

指标聚合必须明确。例如 worst_slack 是所有必需场景的最小值；power 的最大值只能
在同一套经审核场景里比较。保持延迟、吞吐、精度、功能模式不变，否则不属于同场比较。
context 用于比较共同评估口径；每个候选自己的网表/SPEF/报告哈希应另存证据，
不能塞入必须保持相同的 context，否则所有正常候选都会因 context 变化而拒绝。

## 需要扩展的代码

当前路径白名单、哈希绑定、guard_rtl、端口检查与 golden/TB 都是单文件 popcount demo。
多文件工程要统一绑定全部候选文件；保护 filelist，禁绝未登记的 source/include；
把新增 golden、SDC、解析脚本和配置依赖纳入 `frozen_hashes()`，生产部署放到只读镜像。
若更换 agent.py 或加入 CLI agent，该程序仍是可信宿主代码；模型自身只提交数据。
禁止自定义适配器悄悄启用任意命令执行或写入验收目录。

当前实现是串行搜索，只有一个当前最优解；没有断点续跑、Pareto archive、多 agent 调度、
分布式 license 管理或完整费用会计。工程师可以扩展这些能力，但不要夸大初始模板。
