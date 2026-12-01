# aiden估值助手

面向飞机与发动机租赁业务的本地估值 Skill，包含完整模型、配置、测试、航司信用输入和独立估值 Word 报告规范。适用于 WorkBuddy 及其他支持 `SKILL.md` 的智能体。

## 已实现模块

| 文件 | 功能 |
|---|---|
| `src/engine_residual.py` | 逐月三情景残值曲线、机体折旧与发动机 LLP／维修状态调整 |
| `src/lease_returns.py` | 租金、债务摊还、CFADS、DSCR、Equity IRR、MOIC、相同频率融资租赁本息对比和收益报告 |
| `src/lease_financing.py` | 实际日期 XIRR／XNPV、单次放款前杂费及摊销、我方月度与融资方季度混合频率本息对比 |
| `src/asset_valuation.py` | 整机无杠杆 DCF、机体／发动机分摊、维护调整和敏感性矩阵 |
| `src/airline_credit.py` | 五家航司信用评分、锚点校验与 LTV／LRF 信用调整 |
| `src/engine_maintenance_valuation.py` | 单台发动机维护状态 CMV、货机 run-out、残值、半寿恢复预算和 Excel 报告 |

模型规格和校验口径见 `MODEL_SPEC.md`，技能执行规则见 `SKILL.md`，维护状态估值公式与边界见 `docs/发动机维护状态估值.md`。带租约放款项目完整执行 [`docs/带租约发动机放款测算.md`](docs/带租约发动机放款测算.md)，覆盖独立价值、带租约 DCF、融资现金流、实际日期 XIRR、单次杂费、期末 ballon、残值和回测。融资租赁公司正式还款计划可作为初步可接受基准，相同频率与混合频率对比口径见 [`docs/融资租赁还款基准与逐期对比.md`](docs/融资租赁还款基准与逐期对比.md)。公开仓库附全部使用虚构参数的 [`Excel 示例`](examples/engine_lease_financing_demo.xlsx)。当前无租约发动机使用 [`docs/无租约发动机三情景估值.md`](docs/无租约发动机三情景估值.md)，统一分析当前 CMV、run-out 及附加假设租约三种互斥方案。全部 Excel 测算和报告遵循 [`docs/Excel表格输出规范.md`](docs/Excel表格输出规范.md)，统一格式实现为 `src/excel_style.py`。

## WorkBuddy 最简安装

1. 在技能管理页上传整个 `aiden估值助手-WorkBuddy分享包.zip`，或把 ZIP 发给 WorkBuddy 并要求安装完整 Skill。
2. 首次使用时，在技能根目录运行：

   ```bash
   python scripts/setup.py
   ```

3. 脚本会在技能目录内创建 `.venv`、安装依赖并运行全量测试。当前基线为 **60 passed**。
4. 新建对话，输入：`用 aiden估值助手运行完整测算`。

更详细的两种安装方式、安装口令和故障排查见随包《aiden估值助手_WorkBuddy安装与使用教程.docx》及 `START_HERE.md`。

## 手工运行完整测算

环境配置完成后，在技能根目录激活 `.venv`，运行：

```bash
python src/engine_residual.py
python src/lease_returns.py
python src/asset_valuation.py
python src/airline_credit.py
python src/engine_maintenance_valuation.py --config config/trent772b_two_engines.yaml
python -m pytest -q
```

主要报告写入 `outputs/`。模型假设只从 YAML 配置进入，航司信用输入使用 `data/airline_credit_inputs.csv`。Trent 示例中，维护状态模块只读取 `engine_maintenance_valuation` 和 `engine_units`，其他兼容骨架不参与该模块结果。

## 使用边界

- 本地文件夹为唯一真相源；未经用户明确授权，不执行 `git push/pull`。
- 禁止在模型实现中硬编码绝对路径，禁止为命中目标结果反向调参。
- 裸机市场价值与带租约 DCF 分开列示，不得重复相加。
- 维护状态 CMV 不是实时成交报价；半寿恢复预算不是维修厂报价；首限 LLP run-out 不等于发动机物理报废。
- 默认参数用于研究和区间级校准，不构成正式评估或投资建议。
