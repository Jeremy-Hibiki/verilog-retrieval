# NL -> RTL IR Benchmark 项目进度

## Checklist

### Phase 1: 数据提取与清洗
- [x] 分析 JSONL 数据结构，确认提取逻辑
- [x] 编写提取清洗脚本 (`scripts/extract_and_clean.py`)
  - [x] 提取 RTL 代码块
  - [x] 检查包含 module
  - [x] 过滤 Testbench / 非可综合代码
  - [x] 过滤门级/工艺映射代码（含 Verilog 门原语: and/or/not/nand/nor 等）
  - [x] Verible 语法检查
  - [x] Verible 格式化
- [x] 保留原始 JSONL 行号作为文件编号
- [x] 保存到 data/clean 目录（按 10000 分组，9 个批次）

### Phase 2: 构建 IR 数据集 (`scripts/build_ir_datasets.py`)
- [x] 原始数据集：82903 对 {Spec,RTL}
- [x] 归一化数据集：82903 对（去注释、统一 top module 名为 top）
- [x] 难样本数据集：按功能类别拆分为 20 个独立子集 (`hard_<cat>`)

### Phase 3: 评测管线 (`scripts/evaluate.py`)
- [x] Sentence-Transformers + InformationRetrievalEvaluator
- [x] 指标：Recall@{1,5,10,20}, NDCG@{1,5,10,20}, MRR@10
- [x] 离线模式 (`HF_HUB_OFFLINE=1`)
- [x] Flash Attention 2 支持
- [x] 每轮评估后 GC + CUDA 显存回收
- [x] `--test N` 快速调试模式
- [x] 自动发现 `hard_*` 子数据集
- [x] 汇总表格 + JSON + CSV 导出
- [x] 用 voyage-4-nano 和 Qwen3-Embedding-0.6B 通过 --test 200 验证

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
| hard_alu | 26977 | 26977 |
| hard_ram | 25551 | 25551 |
| hard_counter | 9330 | 9330 |
| hard_fsm | 6419 | 6419 |
| hard_mux | 3641 | 3641 |
| ... (共 20 个类别) | | |

### --test 200 验证结果
| 数据集 | 模型 | Recall@1 | NDCG@1 |
|--------|------|----------|--------|
| original | voyage-4-nano | 1.0000 | 1.0000 |
| original | Qwen3-0.6B | 0.9550 | 0.9550 |
| normalized | voyage-4-nano | 0.9800 | 0.9800 |
| normalized | Qwen3-0.6B | 0.9000 | 0.9000 |

## 变更记录
- 门级过滤增加 Verilog 门原语检测
- 文件编号保留原始 JSONL 行号（跳过被过滤的序号）
- 难样本从全局混合改为按类别独立子集（hard_<cat>），同类内检索
- evaluate.py 合并 run_eval.py，增加 GC/CUDA 回收、--test flag、汇总表格
- 修复 evaluator name 中的 `/` 导致路径错误
- 修复 metric key 格式（`_cosine_recall@1` 而非 `_at_k_`）
