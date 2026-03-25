# IC DSE AutoResearch

**用 Karpathy Loop 做数字 IC 架构设计空间探索（Architecture DSE）**

> "综合工具能优化你给它的设计，但不能帮你决定用什么架构。
> 架构选择定义了 PPA 天花板，这是永远不会被 EDA 工具自动化的决策。"

## What This Is

将 [Karpathy 的 autoresearch](https://github.com/karpathy/autoresearch) 模式
移植到数字 IC 前端设计领域。不是优化 RTL 编码风格（那会被 EDA 工具进化替代），
而是在**架构参数空间**中搜索 Pareto 最优配置。

### Karpathy Loop 三要素映射

| 要素 | autoresearch (ML) | 本项目 (IC DSE) |
|------|-------------------|-----------------|
| 可修改文件 | `train.py` | `config.json`（架构参数） |
| 标量指标 | `val_bpb` | cells（面积）+ levels（延迟） |
| 时间预算 | 5 min/experiment | ~60 sec/experiment |
| 功能守门 | — | Icarus 仿真必须 PASS |

### 设计空间

参数化 FIR 滤波器，9 个架构参数，~7000 种组合：

- **架构选择**: Direct Form vs Transposed Form
- **滤波器阶数**: 4 / 8 / 12 / 16 taps
- **数据位宽**: 4–32 bit（影响乘法器面积，∝ width²）
- **对称优化**: 利用系数对称性减半乘法器数量
- **流水线策略**: 输入/输出寄存器

## Quick Start

### 1. 环境准备

```bash
# Ubuntu / RedHat
sudo apt install iverilog yosys python3 git     # Ubuntu
sudo yum install iverilog yosys python3 git     # RedHat (可能需要 EPEL)

# 验证安装
make setup
```

### 2. 跑一次实验

```bash
git init && git add -A && git commit -m "initial"

# 编辑架构参数
vim config.json

# 运行评估（仿真 + 综合）
make evaluate
# 输出: {"pass":true, "cells":456, "levels":12, ...}
```

### 3. 随机搜索基线（对比用）

```bash
chmod +x scripts/autoresearch.sh
./scripts/autoresearch.sh 50    # 跑 50 个随机实验
python3 scripts/plot_pareto.py  # 生成 Pareto front 图
```

### 4. 用 AI Agent 做智能搜索（重点）

```bash
# 方法 A: Claude Code（推荐）
claude   # 在项目目录下启动
# 然后说: "Read program.md and start the DSE experiments"

# 方法 B: 其他 Agent（Codex, Cursor, Aider...）
# 打开项目，指向 program.md
```

Agent 会：读 program.md → 修改 config.json → 运行 make evaluate →
根据结果决定保留或回退 → 选择下一组参数 → 循环

### 5. 对比与可视化

```bash
# 查看实验历史
git log --oneline --graph --all

# 生成 Pareto front 图
python3 scripts/plot_pareto.py

# 查看结果表
column -t -s $'\t' results.tsv
```

## 文件结构

```
├── config.json          # Agent 修改的唯一文件（架构参数）
├── program.md           # Agent 指令（autoresearch 的灵魂）
├── rtl/
│   └── fir_filter.v     # 参数化 FIR 滤波器（两种架构，generate 切换）
├── tb/
│   └── tb_fir.v         # 自检测试平台（脉冲响应验证）
├── scripts/
│   ├── evaluate.py      # 评估引擎（仿真+综合+指标提取）
│   ├── autoresearch.sh  # 随机搜索基线脚本
│   └── plot_pareto.py   # Pareto front 可视化
├── Makefile             # 构建系统
├── results.tsv          # 实验结果记录
└── README.md
```

## 公众号文章写作备忘

### 核心叙事

> IC 圈对"AI 写 RTL"持怀疑态度是正确的——编码风格优化终将被 EDA 工具替代。
> 但"AI 辅助架构 DSE"是完全不同的事。架构选择（Direct vs Transposed、
> 位宽、流水级数、资源共享策略）决定了 PPA 天花板，这些决策永远需要工程师。
> Karpathy Loop 让 AI 在工程师划定的架构邻域内快速搜索局部最优解。

### 文章结构建议

1. **Hook**: Karpathy 一夜跑 100 个实验的故事 → "搬到 IC 综合优化？"
2. **问题本质**: 区分 "coding style optimization" vs "architecture DSE"
3. **Demo 展示**: Pareto front 图 + git graph 截图
4. **关键发现**: Agent 找到了哪些非直觉的 Pareto 最优点
5. **对比**: Agent 搜索 vs 随机搜索的效率差异
6. **延伸**: 从 FIR → 任何参数化 IP 的 DSE（SerDes, NoC, Cache...）
7. **复现指南**: 给读者的 setup 步骤

### 预期结果（供参考）

- 面积最小配置: arch=0(Direct), taps=4, dw=8, cw=8, symm=1
- 延迟最小配置: arch=1(Transposed), taps=4, dw=8, cw=8, reg_out=1
- 最佳平衡: 需要实际跑出来看

### 关键截图

1. `git log --graph --all --oneline` 的分支图（模仿 Karpathy 原图效果）
2. Pareto front 散点图（Direct vs Transposed 用不同颜色）
3. 随机搜索 vs Agent 搜索的实验效率对比

## License

MIT — 随便用，注明出处就好
