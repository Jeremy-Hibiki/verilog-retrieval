# NL -> RTL IR Benchmark

一个用于评估自然语言到 RTL 代码检索（Information Retrieval）模型的 Benchmark，类似 CoIR。

## 项目结构

```
verilog-retrieval/
├── data/
│   ├── raw/                          # 原始数据（CodeV SFT JSONL）
│   │   └── codev_r1_sft.jsonl
│   ├── clean/                        # 清洗后的 {Spec, RTL} 对
│   │   ├── 00000-09999/              # 按序号分批，每批 10000
│   │   │   ├── 00000.convertBackground.txt
│   │   │   ├── 00000.convertBackground.v
│   │   │   └── ...
│   │   └── stats.json
│   └── ir/                           # IR 评测数据集
│       ├── original/                  # 原始 {Spec, RTL} 对
│       ├── normalized/                # 归一化（去注释、统一 module 名为 top）
│       ├── hard_alu/                  # 难样本：ALU 类（同类内检索）
│       ├── hard_ram/                  # 难样本：RAM 类
│       ├── hard_counter/              # 难样本：counter 类
│       ├── ...                        # 共 20 个 hard_<cat> 子集
│       └── category_stats.json
├── results/                          # 评测结果
│   ├── all_results.json              # 原始结果
│   └── summary.csv                   # 汇总表格
├── scripts/
│   ├── extract_and_clean.py          # Step 1: 数据提取与清洗
│   ├── build_ir_datasets.py          # Step 2: 构建 IR 数据集
│   └── evaluate.py                   # Step 3: 运行评测
└── pyproject.toml
```

## 依赖安装

```bash
# Verible 工具链（用于语法检查和格式化）
# https://github.com/chipsalliance/verible

uv sync
```

## 使用方法

### Step 1: 数据提取与清洗

```bash
uv run python scripts/extract_and_clean.py
```

**过滤规则：** 无代码块 → 无 module → Testbench → 门级（含 Verilog 门原语）→ Verible 语法失败 → 格式化。

文件名保留原始 JSONL 行号，被过滤的条目序号跳过。命名：`{NNNNN}.{module_name}.txt/.v`，每 10000 条一个子目录。

### Step 2: 构建 IR 数据集

```bash
uv run python scripts/build_ir_datasets.py
```

生成以下数据集：

| 数据集 | 说明 | 规模 |
|--------|------|------|
| `original` | 原始 {Spec, RTL} 对 | ~83K |
| `normalized` | 去注释、top module 重命名为 `top` | ~83K |
| `hard_<cat>` | 按功能类别拆分，同类内检索（20 个子集） | 各 195~27K |

每个子集包含 `queries.json`、`corpus.json`、`relevant_docs.json`。

难样本的检索范围仅限于同类别模块（如 26977 个 ALU 互相竞争），模型必须在功能近似的设计中找到正确匹配。

### Step 3: 运行评测

```bash
# 全量评测所有模型（自动发现 hard_* 子集）
HF_HUB_OFFLINE=1 uv run python scripts/evaluate.py

# 指定模型
HF_HUB_OFFLINE=1 uv run python scripts/evaluate.py \
    voyageai/voyage-4-nano \
    Qwen/Qwen3-Embedding-0.6B

# 快速调试：只用前 N 条
HF_HUB_OFFLINE=1 uv run python scripts/evaluate.py --test 200
```

评测完成后输出对比表格，同时保存 `results/all_results.json` 和 `results/summary.csv`。

**评测指标：** Recall@{1,5,10,20}, NDCG@{1,5,10,20}, MRR@10

**可用模型：**

| 模型 | 参数量 |
|------|--------|
| `voyageai/voyage-4-nano` | 340M |
| `Qwen/Qwen3-Embedding-0.6B` | 600M |
| `Qwen/Qwen3-Embedding-4B` | 4B |
| `jinaai/jina-embeddings-v4-vllm-code` | 3B |

## 数据统计

| 阶段 | 数量 |
|------|------|
| 原始数据 | 87,321 |
| 清洗后 | 82,903 |
| IR 数据集 (original/normalized) | 82,903 |
| 难样本子集 | 20 个类别 |
