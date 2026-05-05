# NL -> RTL IR Benchmark

评估 Embedding 模型在自然语言到 RTL 代码检索（IR）任务上的表现，类似 CoIR。

## 项目结构

```
verilog-retrieval/
├── data/
│   ├── raw/               # 原始 JSONL
│   ├── clean/              # 清洗后 {Spec, RTL} 对，按 10000 分批
│   └── ir/                 # IR 评测数据集
│       ├── original/
│       ├── normalized/
│       ├── hard_*/         # 13 个按功能类别拆分的子集
│       └── category_stats.json
├── results/                # 评测结果
├── scripts/
│   ├── extract_and_clean.py
│   ├── build_ir_datasets.py
│   └── evaluate.py
└── pyproject.toml
```

## 依赖安装

```bash
uv sync
```

## 使用方法

### Step 1: 数据提取与清洗

```bash
uv run scripts/extract_and_clean.py
```

**过滤规则：** 无代码块 → 无 module → Testbench → 门级（含 Verilog 门原语）→ Verible 语法失败 → 格式化 → 精确去重 → AST 归一化去重（标识符无关的结构重复）。

文件名保留原始 JSONL 行号，被过滤的条目序号跳过。命名：`{NNNNN}.{module_name}.txt/.v`，每 10000 条一个子目录。

### Step 2: 构建 IR 数据集

```bash
uv run scripts/build_ir_datasets.py
```

- **`original`** — 原始 {Spec, RTL} 对 (79,738)
- **`normalized`** — 去注释、top module 重命名为 `top` (79,738)
- **`hard_<cat>`** — 按功能类别拆分的 20 个子集，同类内检索，模型须在功能近似的设计中找到正确匹配

### Step 3: 运行评测

```bash
# 全量评测
HF_HUB_OFFLINE=1 uv run scripts/evaluate.py

# 指定模型
HF_HUB_OFFLINE=1 uv run scripts/evaluate.py voyageai/voyage-4-nano Qwen/Qwen3-Embedding-0.6B

# 指定数据集（"hard" 展开为所有 hard_*）
HF_HUB_OFFLINE=1 uv run scripts/evaluate.py -d original hard
HF_HUB_OFFLINE=1 uv run scripts/evaluate.py -d hard_alu hard_fsm

# 快速调试
HF_HUB_OFFLINE=1 uv run scripts/evaluate.py --test 200 voyageai/voyage-4-nano

# 列出可用数据集
uv run scripts/evaluate.py --list
```

评测完成后输出对比表格，保存 `results/all_results.json` 和 `results/summary.csv`。

**评测指标：** Recall@{1,5,10,20}, NDCG@{1,5,10,20}, MRR@10

## 数据统计

| 数据集 | 查询数 |
|--------|--------|
| original | 79,738 |
| normalized | 79,738 |
| hard_alu | 26,403 |
| hard_ram | 24,881 |
| hard_counter | 9,193 |
| hard_fsm | 6,371 |
| hard_register | 5,872 |
| hard_decoder | 3,196 |
| hard_mux | 3,098 |
| hard_serial | 3,016 |
| hard_timer | 2,711 |
| hard_fifo | 2,182 |
| hard_display | 2,077 |
| hard_checker | 1,154 |
| hard_pipeline | 650 |
