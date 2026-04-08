# 测试数据生成skill

这是一个面向问卷、量表和 SEM 约束的测试数据生成工具。它用于按明确统计目标生成数据，并输出可审计的配置与结果。

## 适用场景

- 问卷测试数据生成
- 量表题项生成
- 中介 / 调节模型下的数据生成
- 按信度、CFA、bootstrap、参数覆盖率等条件迭代生成数据

## 主要能力

- 生成简单随机值
- 生成结构化测试表
- 生成问卷 / 量表 / SEM 约束数据
- 输出 manifest，记录字段级统计、阈值、目标参数、seed、生成参数和迭代历史

当前支持的统计目标包括：

- `Cronbach alpha`
- `CFA fit`
- 中介路径显著性
- 调节交互显著性
- bootstrap 置信区间宽度
- 参数覆盖率
- bootstrap 稳定性

## 环境要求

- Python 3.11
- R
- R 包：
  - `jsonlite`
  - `lavaan`
  - `semTools`
  - `simsem`
  - `psych`

安装 Python 依赖：

```bash
pip install -r requirements-tabular.txt
```

## 快速开始

检查环境：

```bash
python3 scripts/check_environment.py
```

运行基础示例：

```bash
python3 scripts/orchestrate_request.py assets/fit.sem.json
```

运行更严格的示例：

```bash
python3 scripts/orchestrate_request.py assets/fit.sem.stress.json
```

## Docker

构建镜像：

```bash
docker build \
  --build-arg PYTHON_PROFILE=tabular \
  --build-arg INSTALL_SEM=1 \
  -t test-data-skill:latest .
```

运行示例：

```bash
docker run --rm -it test-data-skill:latest \
  python3 scripts/orchestrate_request.py assets/fit.sem.stress.json
```

## 输入要求

做问卷 / 量表 / SEM 生成时，至少要提供：

- `rows`
- `constructs`
- `structural_model`
- `tests`
- `thresholds`

如果要求 `parameter_coverage`，还必须提供：

- `target_coefficients`

如果还要附加非量表字段，可以提供：

- `observed_fields`

当前支持的附加字段类型：

- `categorical`
- `ordinal`
- `boolean`
- `continuous`

可参考：

- [fit.sem.json](/Users/regen-bio/CODE/大模型随机性测试/assets/fit.sem.json)
- [fit.sem.stress.json](/Users/regen-bio/CODE/大模型随机性测试/assets/fit.sem.stress.json)

## 输出结果

每次生成会输出：

- 数据集
- 运行报告
- manifest

manifest 中会记录：

- 每个字段的均值、方差、标准差、最小值、最大值或类别分布
- 请求中的检验目标和阈值
- 目标参数
- seed
- 后端
- 生成参数
- 迭代历史

## 使用边界

本 skill 只能用于测试、仿真、教学、方法验证和流程联调。

不得使用本 skill 伪造真实研究数据、业务数据、实验数据、审计材料或任何需要真实来源与真实采集过程支撑的数据成果。也不得将生成结果冒充为真实观察数据、真实问卷回收数据或真实实验记录。
