# RTL AutoResearch Starter

一套给公众号读者动手试的最小模板。让模型提交候选 RTL，让独立脚本验收；
失败不动当前最优版本，改进留下证据，预算用完就停。工程师负责规格和最终验收。

这是父仓库里的独立示例，不修改已有 FIR 工程，也不复用其可变阶数、位宽评分。
本例固定功能、固定接口、固定 8-bit 输入精度，避免通过降低规格改善指标。

## 能做什么

`模型提案 → 白名单检查 → 新工作目录 → 全输入仿真 → 等价检查 → 综合 → 硬门槛 → 保留/拒绝`

示例是 8-bit popcount，逐个仿真全部 256 个二进制输入，并用 Yosys SAT 检查
与独立算术参考的组合等价。默认只优化 Yosys 通用门级 cell 数。
**门数不是物理面积；本例没有真实时序、功耗、CDC/RDC、低功耗或 signoff 结论。**

默认提案器是人工写好的确定性 demo：错误实现、平衡加法树、重复候选。
它用于测试闭环，不是 AI 搜索实验。加法树是否比基线好，必须由实际综合决定。
可选 OpenAI Responses API 提案器会真正调用模型；未配置、未显式选择时不联网、不花 token。

## 运行

需要 Python 3.10+，Linux/macOS 或 Windows WSL。Python 部分只用标准库。
仿真与综合需要自行装好 `iverilog`、`vvp` 和 `yosys`。

```bash
# Ubuntu/Debian 示例；需要联网与安装权限
sudo apt-get update
sudo apt-get install -y iverilog yosys

# 从仓库根目录进入独立模板
cd templates/rtl-autoresearch-starter
python3 -m unittest discover -s tests -v
python3 autoresearch.py --config config.demo.json --out runs/demo-001
```

输出目录必须不存在，防止读取上次留下的报告。再次运行用新目录名。
`runs/.../history.jsonl` 保存每次决策；`best/rtl/dut.v` 保存当前最佳候选；
`best/origin.json` 指向其证据目录；`summary.json` 显示停止原因和人工验收状态。
原始 `rtl/dut.v` 不会被自动覆盖。需要继续研究时，由人复核后决定是否更新基线。

默认最多 4 轮候选、300 秒墙钟预算、每次评估 30 秒，另有连续无改进停止条件。
超时、工具失败、缺少报告、缺少 PASS、非有限指标均不予通过。
先验证基线；基线不通过，直接停止，不让模型对坏的评价环境继续搜索。

## 使用真实模型（可选，会产生 API 费用）

适配器通过结构化输出返回完整候选文件，模型没有 shell 或文件写入工具。
模型名称由你指定，需要支持 Responses API 和结构化输出；不绑定某个最新模型。

```bash
# 在本机安全地设置 OPENAI_API_KEY；不要提交密钥或在共享终端显示密钥
export OPENAI_MODEL='填入你有权限使用的模型名称'
python3 autoresearch.py --config config.openai.json --out runs/model-001
```

API 适配器每次请求最多 4096 输出 token，不自动重试付费请求。模型拒绝、响应未完成、
JSON 不合法等情况记为 ERROR，不算功能失败或成功。usage 取自 API 元数据并写入日志。
轮数和墙钟预算**不是账户费用的硬上限**；本地超时也不能保证服务器取消推理或不计费。
请同时配置服务端费用限制。接入企业 RTL 前，先确认公司数据政策及模型服务条款。

可以把可信的 `agent_command` 替换成其他适配器。协议是 stdin JSON → stdout JSON。
不要让新适配器任意写验证目录；不要开启无人确认的全权限 shell。

## 保护范围

提案只允许完整替换 `rtl/dut.v`。路径穿越、其他路径、重复 JSON key、DUT 内的
系统任务/预处理指令/部分仿真与综合差异构造会被拒绝。参考、testbench、核心脚本、
基线、任务书及所用 config 的 SHA-256 会在运行中复核。候选与报告也用 SHA-256 绑定。
评估口径 context 必须与基线一致，所有配置的硬指标通过后才比较优化目标。

这不是安全沙箱。自定义提案器、评估器仍是同用户权限的本地程序，工具本身可能有漏洞，
文本过滤不是 Verilog 安全解析器，hash 检查也挡不住同权限恶意进程。对不可信 agent/RTL
应另设隔离用户或容器、只读评估镜像、无网络评估环境、资源配额和独立证据收集。
新增评估依赖时要扩展可信文件清单。不要在含密钥、公司源码的共享目录试运行不可信工具。

## 接入真实工程

替换 `evaluator_command` 即可接入可信评估流程；接口和 VCS/DC 接入注意事项见
[docs/eda-integration.md](docs/eda-integration.md)。这只是接入合同与说明，
**没有声称现成适配了你的 VCS、DC、工艺库、SDC 或项目 signoff 流程**。
当前守卫、端口检查和验证对象有意限定在小型组合电路；迁移到时序 IP 需要工程修改。

## 验证状态

交付时的真实执行记录见 [docs/validation.md](docs/validation.md)。Python 控制器测试
使用明确标记的 mock 指标检查保留、拒绝、去重和回退语义；mock 不能证明 RTL 正确。
EDA 集成测试在工具缺失时显示 SKIP，绝不转换成 PASS。真实模型 API 本次未调用。

## 参考

- 思路来源：[Karpathy autoresearch](https://github.com/karpathy/autoresearch)。本模板为独立实现。
- [Yosys symbolic model checking](https://yosyshq.readthedocs.io/projects/yosys/en/latest/using_yosys/more_scripting/model_checking.html)
- [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [OpenAI Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create/)

MIT 许可见本目录 LICENSE。没有附带商业工具、PDK、工艺库或你的任何项目源码。
