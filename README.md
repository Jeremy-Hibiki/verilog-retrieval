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
│   │   │   ├── 00000.convertBackground.txt  # 自然语言 Spec
│   │   │   ├── 00000.convertBackground.v    # RTL 代码（经 Verible 格式化）
│   │   │   └── ...
│   │   ├── 10000-19999/
│   │   └── stats.json                # 提取统计
│   └── ir/                           # IR 评测数据集
│       ├── original/                  # 原始 {Spec, RTL} 对
│       ├── normalized/                # 归一化（去注释、统一 module 名）
│       ├── hard_samples/              # 难样本（功能近似的模块）
│       └── category_stats.json        # 功能类别统计
├── results/                          # 评测结果输出
├── scripts/
│   ├── extract_and_clean.py          # Step 1: 数据提取与清洗
│   ├── build_ir_datasets.py          # Step 2: 构建 IR 数据集
│   └── evaluate.py                   # Step 3: 运行评测
└── pyproject.toml
```

## 依赖安装

```bash
# 需要 Verible 工具链（用于语法检查和格式化）
# Ubuntu/Debian: 参见 https://github.com/chipsalliance/verible

# Python 依赖
uv sync
```

## 使用方法

### Step 1: 数据提取与清洗

从原始 JSONL 中提取 RTL 代码，经过多层过滤和格式化：

```bash
uv run python scripts/extract_and_clean.py
```

**过滤规则：**
- 无 RTL 代码块的回答 → 丢弃
- 不包含 module → 丢弃
- Testbench（含 `$display`/`$finish` 等系统任务 + `initial` 块）→ 丢弃
- 门级/工艺映射代码（标准单元、Verilog 门原语）→ 丢弃
- Verible 语法检查失败 → 丢弃
- 通过后由 Verible 格式化

**输出格式：**
- 文件名保留原始 JSONL 行号（被过滤的条目序号跳过）
- 命名：`{NNNNN}.{module_name}.txt` / `.v`
- 每 10000 条为一个子目录

### Step 2: 构建 IR 数据集

将清洗后的数据组织为 IR 评测格式（queries / corpus / relevant_docs）：

```bash
uv run python scripts/build_ir_datasets.py
```

生成三个数据集：

| 数据集 | 说明 | 规模 |
|--------|------|------|
| `original` | 原始 {Spec, RTL} 对 | ~83K |
| `normalized` | 去注释、top module 统一重命名为 `top` | ~83K |
| `hard_samples` | 按功能类别（ALU/RAM/counter 等 20 类）分组，同类模块互为难负例 | ~116K |

每个数据集包含：
- `queries.json` — `{query_id: spec_text}`
- `corpus.json` — `{doc_id: rtl_code}`
- `relevant_docs.json` — `{query_id: [relevant_doc_ids]}`

### Step 3: 运行评测

使用 Sentence-Transformers 加载 Embedding 模型，通过 `InformationRetrievalEvaluator` 计算 IR 指标：

```bash
# 评测默认的 4 个模型（全部 3 个数据集）
HF_HUB_OFFLINE=1 uv run python scripts/evaluate.py

# 只评测指定模型
HF_HUB_OFFLINE=1 uv run python scripts/evaluate.py voyageai/voyage-4-nano

# 评测多个模型
HF_HUB_OFFLINE=1 uv run python scripts/evaluate.py \
    voyageai/voyage-4-nano \
    Qwen/Qwen3-Embedding-0.6B
```

> 设置 `HF_HUB_OFFLINE=1` 使用本地缓存的模型，避免网络超时。

**评测指标：**
- Recall@1, Recall@5, Recall@10, Recall@20
- NDCG@1, NDCG@5, NDCG@10, NDCG@20
- Accuracy@1, MRR@10

**可用模型（已缓存到本地）：**

| 模型 | 参数量 |
|------|--------|
| `voyageai/voyage-4-nano` | 340M |
| `Qwen/Qwen3-Embedding-0.6B` | 600M |
| `Qwen/Qwen3-Embedding-4B` | 4B |
| `jinaai/jina-embeddings-v4-vllm-code` | 3B |

### 查看结果

评测结果保存在 `results/` 目录：

```bash
# 单模型结果
cat results/voyage-4-nano/original/InformationRetrieval_voyageai_voyage-4-nano_original.csv

# 所有模型汇总
cat results/all_results.json
```

## 数据统计

原始数据 87,321 条 → 清洗后 82,903 条：

| 过滤原因 | 数量 |
|----------|------|
| 无代码块 | 30 |
| 无 module | 853 |
| Testbench | 99 |
| 门级代码 | 683 |
| 语法失败 | 2,753 |
| **成功** | **82,903** |
