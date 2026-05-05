你根据这个文档的描述，进行任务执行，并在 @PROGRESS.md 中记录你的计划、执行情况、结果等，建立一个 Checklist，每次都检查 Checklist，确保任务完成。

全部完成后，输出一个短语：`<promise>COMPLETE</promise>`

## 任务目标
建立一个 NL -> RTL 的 IR Benchmark，类似 CoIR

## 数据来源
来自 CodeV 模型的 SFT 数据，位于 @data/raw/codev_r1_sft.jsonl，约 80K 条，每一行应该是包含了自然语言提示和对应的 RTL 代码生成结果。你首先应该提取、清洗数据集，保存到 @data/clean，并遵循后述原则。

## 可用工具
- [Verible 工具链](https://github.com/chipsalliance/verible)，包含 `verible-verilog-format`、`verible-verilog-syntax` 等命令，具体用法请使用 `--helpfull` 选项查看，或者查阅：https://chipsalliance.github.io/verible/
- [PySlang 库](https://github.com/MikePopoloski/slang)，一个 verilog parser，可以编写 Python 脚本进行代码解析、语法检查、代码操作等，文档：https://sv-lang.com/

## 数据处理
### 提取规则
- 每一个数据，按 `.txt` 和 `.v` 两个文件保存，分别对应自然语言提示和对应的 RTL 代码，**文件名一致**
- 命名规范：`NNNNN.mmmm.txt` / `NNNNN.mmmm.v`，其中 `NNNNN` 是编号，按 jsonl 中的顺序由 0 开始依次编号，填充至 5 位，`mmmm` 是 RTL 代码中的 top module 名称，存在多个 module 时，选择第一个作为 top module
- 每一条数据中，大模型的响应可能包含除了 RTL 代码的其他信息，就像一个正常的回答一样，因此**需要提取 RTL 代码块**
- 自然语言提示可以认为是这个 RTL 的 Spec
- 为了方便使用，按 10000 个为一组，保存为一个文件夹，文件夹名称为 `NNNNN-NNNNN`，分别为起始编号和终止编号，中间用 `-` 连接

### 清洗规则
- 每个 RTL 代码应至少包含一个 module，否则丢弃
- 每个 RTL 代码应该是可综合的的代码，对于 Testbench 等非可综合代码，丢弃
- 每个 RTL 代码应该是人类正常可能编写 RTL Verilog 代码，对于门级形式的、工艺映射后的，丢弃
- 每个 RTL 代码都应通过语法检查，否则丢弃
- 每个 RTL 都要经过 Verible 工具链的格式化，保留注释


## 建立 IR 数据集
使用 Recall@1 和 nDCG@{1,5,10} 作为评估指标，建立一个 IR 数据集，用于评估 IR 模型的效果。分几个数据集：
1. 原始的提取出的 {Spec,RTL} 对
2. 归一化数据集：对 RTL 做归一化后的 {Spec,RTL} 对，具体来说：去除注释、统一 top module 名称（都叫 top）
3. 难样本数据集：考查模型在功能近似的 RTL 代码上的区分度，如都是 ALU 模块，但是位宽不同、运算类型不同等。你可以自行判断、构思如何构建这个数据集

## 评测方式
使用 Sentence-Transformers 库，加载向量模型，然后使用 Recall@1 和 nDCG@{1,5,10,20} 作为评估指标，评估模型的效果。
具体的，使用 `sentence_transformers.sentence_transformer.evaluation.InformationRetrievalEvaluator` 作为评估方式，提供 `queries`、`corpus`、`relevant_docs` 等参数。具体查看 https://sbert.net/docs/package_reference/sentence_transformer/evaluation.html#informationretrievalevaluator

## 可用模型

直接以 HuggingFace 模型 ID 进行加载，你现在可用的有
- voyageai/voyage-4-nano (优先, 仅340M)
- Qwen/Qwen3-Embedding-0.6B (优先, 600M)
- Qwen/Qwen3-Embedding-4B (4B)
- jinaai/jina-embeddings-v4-vllm-code (3B)
