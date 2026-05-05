# NL -> RTL IR Benchmark 项目进度

## Checklist

### Phase 1: 数据提取与清洗
- [x] 分析 JSONL 数据结构，确认提取逻辑
- [x] 编写提取清洗脚本 (`scripts/extract_and_clean.py`)
  - [x] 提取 RTL 代码块
  - [x] 检查包含 module
  - [x] 过滤 Testbench / 非可综合代码
  - [x] 过滤门级/工艺映射代码（含 Verilog 门原语）
  - [x] Verible 语法检查
  - [x] Verible 格式化
- [x] 保留原始 JSONL 行号作为文件编号
- [x] 保存到 data/clean 目录（按 10000 分组）

### Phase 2: 构建 IR 数据集 (`scripts/build_ir_datasets.py`)
- [x] 原始数据集：82903 对 {Spec,RTL}
- [x] 归一化数据集：82903 对（去注释、统一 top module 名为 top）
- [x] 难样本数据集：115736 对（20 个功能类别）

### Phase 3: 评测管线 (`scripts/evaluate.py`)
- [x] 设置 Sentence-Transformers 评测
- [x] 使用 InformationRetrievalEvaluator
- [x] 评测指标：Recall@{1,5,10,20}, nDCG@{1,5,10,20}, Accuracy@1, MRR@10
- [x] 支持离线模式 (HF_HUB_OFFLINE=1)
- [ ] 运行评测并记录结果（需较长时间运行）

### Phase 4: 文档
- [x] README.md 使用说明

## 统计数据

### 提取清洗结果
| 指标 | 数量 |
|------|------|
| 原始数据 | 87321 |
| 无代码块 | 30 |
| 无 module | 853 |
| Testbench | 99 |
| 门级代码 | 683 |
| 语法失败 | 2753 |
| 格式化失败 | 0 |
| **成功** | **82903** |

### IR 数据集规模
| 数据集 | 查询数 | 语料数 |
|--------|--------|--------|
| original | 82903 | 82903 |
| normalized | 82903 | 82903 |
| hard_samples | 115736 | 115736 |

### 功能类别分布 (top 10)
| 类别 | 数量 |
|------|------|
| alu | 26977 |
| ram | 25551 |
| other | 22247 |
| counter | 9330 |
| fsm | 6419 |
| mux | 3641 |
| shift_register | 3390 |
| decoder | 3025 |
| register | 2983 |
| display | 2406 |

## 修复记录
- 门级过滤增加 Verilog 内置门原语检测（and/or/not/nand/nor/xor/xnor/buf）
- 文件编号改为保留原始 JSONL 行号（被过滤的条目跳过序号）
- evaluate.py 增加 HF_HUB_OFFLINE=1 离线模式支持
