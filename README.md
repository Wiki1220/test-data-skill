# 测试数据生成skill

这是一个面向问卷、量表和 SEM 约束生成的项目。它的核心不是“验证已有数据”，而是**按明确统计目标造数据**，并在生成过程中持续校验，直到满足条件或明确说明哪些条件无法同时满足。

## 项目定位

当前主线能力只有三类：

- 简单随机值生成
- 结构化表格生成
- 问卷 / 量表 / SEM 约束下的数据生成

其中最核心的是第三类。项目支持：

- `Cronbach alpha`
- `CFA fit`
- 中介路径显著性
- 调节交互显著性
- bootstrap 置信区间宽度
- 参数覆盖率
- bootstrap 稳定性

项目不会声称完成因果识别。即使路径显著、bootstrap 通过，也不等于因果成立。

## 当前不做的事情

以下内容已经从主线里移除，避免项目定位漂移：

- 机器学习 utility 目标
- 下游模型保真一类目标
- 通用业务表合成平台定位

如果未来需要这些能力，应该单独做分支，而不是继续混在这个仓库里。

## 目录结构

```text
assets/       示例输入规格和示例数据
scripts/      运行入口、生成后端、报告逻辑、R 校验脚本
references/   输入要求与后端说明
tests/        单元测试
outputs/      运行生成的数据，不纳入版本控制
reports/      运行生成的报告与 manifest，不纳入版本控制
```

## 环境要求

- Python 3.11
- R
- R 包：
  - `jsonlite`
  - `lavaan`
  - `semTools`
  - `simsem`
  - `psych`

Python 依赖见 [requirements-tabular.txt](/Users/regen-bio/CODE/大模型随机性测试/requirements-tabular.txt)。

## 本地运行

先检查环境：

```bash
python3 scripts/check_environment.py
```

运行基础 SEM 示例：

```bash
python3 scripts/orchestrate_request.py assets/fit.sem.json
```

运行更严格的压力示例：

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

运行压力示例：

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

示例见：

- [fit.sem.json](/Users/regen-bio/CODE/大模型随机性测试/assets/fit.sem.json)
- [fit.sem.stress.json](/Users/regen-bio/CODE/大模型随机性测试/assets/fit.sem.stress.json)

## 输出产物

每次生成至少会输出三类结果：

- 生成数据集
- 运行报告
- manifest

manifest 会记录：

- 字段级统计
  - 均值
  - 方差
  - 标准差
  - 最小值
  - 最大值
  - 类别分布
- 请求里的检验目标
- 阈值
- 目标参数
- seed
- 后端
- 生成参数
- 迭代历史

## 当前真实能力边界

现在这个项目已经适合公开发布，但应明确标为 `alpha`：

- 它已经能完成一类清晰问题：统计约束下的问卷/量表数据生成
- 它还不是通用 synthetic data 平台
- 它还不支持多表关系、时间序列、复杂业务流水、隐私保护生成

## 开发与测试

运行测试：

```bash
python3 -m unittest discover -s tests
```

编译检查：

```bash
env PYTHONPYCACHEPREFIX=/tmp/pycache python3 -m py_compile scripts/*.py tests/*.py
```

## 使用边界

本 skill 只能用于测试、仿真、教学、方法验证和流程联调。

不得使用本 skill 伪造真实研究数据、业务数据、实验数据、审计材料或任何需要真实来源与真实采集过程支撑的数据成果。也不得将生成结果冒充为真实观察数据、真实问卷回收数据或真实实验记录。
