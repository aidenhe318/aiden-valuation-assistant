# aiden估值助手 / aiden Valuation Assistant

面向飞机与发动机租赁业务的估值工具集：残值曲线、租赁收益、整机/发动机分拆估值、发动机维护状态估值与航司信用评估。
A valuation toolkit for aircraft and engine leasing: residual curves, lease returns, airframe/engine split valuation, engine maintenance-adjusted valuation, and airline credit assessment.

**当前版本 / Current version：V2**（见 [`v2/`](v2/)）｜ **历史版本 / Legacy：V1**（见 [`v1/`](v1/)）

---

## 中文介绍

**aiden估值助手**是一个本地优先的航空租赁估值模型套件。核心设计理念：**整机 = 机体 + 发动机**，两者价值行为根本不同（机体随龄单调贬值，发动机随 LLP 寿命件循环数阶梯跳变），必须分开建模。

- **V2（当前版本）**：完整技能包形态，可直接安装到 WorkBuddy 等支持 `SKILL.md` 的智能体。五大模块全部实现——残值估值、租赁收益、整机/发动机分拆 DCF 估值、五家航司信用评估、单台发动机维护状态估值，测试基线 60 passed。
- **V1（初版）**：GitHub 代码仓库形态，仅实现残值估值引擎，租赁收益与资产估值模块在设计稿阶段。

### 目录结构

```
├── v1/    # aiden估值助手 V1 版本（2026-11-18 初版，仅残值引擎，保留归档）
└── v2/    # aiden估值助手 V2 版本（当前版本，完整五模块技能包）
```

### 快速开始（V2）

```bash
cd v2
python scripts/setup.py    # 创建 .venv、安装依赖、运行全部测试（基线 60 passed）
python src/engine_residual.py   # 残值曲线
python src/lease_returns.py     # 租赁收益 IRR / DSCR / MOIC
python src/asset_valuation.py   # 整机与部件 DCF 估值
python src/airline_credit.py    # 航司信用评分与 LTV/LRF 调整
python src/engine_maintenance_valuation.py --config config/trent772b_two_engines.yaml
```

最后一项生成双发维护状态估值示例：当前 CMV、货机 run-out、残值和半寿恢复预算。公式与使用边界见 [`v2/docs/发动机维护状态估值.md`](v2/docs/发动机维护状态估值.md)。带租约放款项目现支持裸机价值与带租约 DCF 分离、实际日期债务 XIRR、单次放款前杂费、月度／季度混合频率本息对比和期末 ballon 回测，完整流程见 [`v2/docs/带租约发动机放款测算.md`](v2/docs/带租约发动机放款测算.md)，还款基准见 [`v2/docs/融资租赁还款基准与逐期对比.md`](v2/docs/融资租赁还款基准与逐期对比.md)。公开仓库提供全部使用虚构参数的 [`Excel 示例`](v2/examples/engine_lease_financing_demo.xlsx)，不上传正式项目工作簿。当前无租约发动机采用 [`v2/docs/无租约发动机三情景估值.md`](v2/docs/无租约发动机三情景估值.md)，分析当前 CMV、run-out 和附加假设租约三种互斥方案。Excel 报告统一遵循 [`v2/docs/Excel表格输出规范.md`](v2/docs/Excel表格输出规范.md)：紧凑行高、内容适配列宽、水平及垂直居中、自动换行，默认无冻结和无筛选。

WorkBuddy 用户直接上传 `v2/` 目录（或以 `v2/` 打包的 ZIP）安装技能，详见 [`v2/START_HERE.md`](v2/START_HERE.md) 与随包教程。

### 版本对比（V1 → V2）

| 维度 | V1（初版） | V2（当前版） |
|---|---|---|
| 形态 | GitHub 代码仓库 | 可分发技能包（SKILL.md + 完整本地项目） |
| 实现模块 | 仅模块③残值估值引擎 | 五大核心模块＋带租约放款融资工具：残值、租赁收益、分拆估值、航司信用、发动机维护状态估值、实际日期 XIRR 与混合频率还款对比 |
| 残值曲线方法 | 从当前 CMV 出发，按锚点加权平均衰减率外推 | 按出厂机龄锚定（当前机龄点锚 CMV，15/20/25 年出厂点锚原值比例），对数线性插值，锚点扣除发动机基准价值避免重复计算 |
| LLP 计提 | 阈值前线性计提 | 硬阶梯：阈值以上不计提，阈值处全额计提，跳变量精确等于组 share × 计提强度 |
| 发动机价值地板 | 归零（max(v, 0)） | part-out 地板：半寿价值的 12%，残值与维护状态估值共用同一假设 |
| 维护状态估值 | 无 | HLV 锚点 + 性能恢复/LLP 双状态调整，货机利用率 run-out，半寿恢复预算与恢复净值 |
| LRF 校准 | 0.70%/月（与市场租金 $230–250k 存在联动矛盾，仅告警） | 0.95%/月（月租约 $228k，与市场租金一致，消除矛盾） |
| 信用评估 | 单一打分配置占位 | 五家航司（Ryanair / AirAsiaX / Delta / easyJet / Lufthansa）分项复算、锚点校验、LTV/LRF 信用调整 |
| 智能体集成 | 无 | SKILL.md 技能定义 + 安装口令 + 一键 setup 脚本 |
| 报告交付 | CSV 输出 | 四份 Excel 报告 + 独立估值 Word 报告规范（DOCX 交付）＋脱敏放款测算示例 |
| 测试 | 残值引擎测试 | 7 个测试文件、60 项测试基线 |

### 数据来源与免责

默认参数来自公开行业资料（IBA、Ishka、mba Aviation、Aircraft Commerce、AerCap/Aircastle 披露等），仅区间级校准，不构成投资建议。Trent 772B-60 示例中的发动机履历和维修成本为案例输入，不代表实时市场报价。仅用于学习与技术演示。

---

## English

**aiden Valuation Assistant** is a local-first valuation suite for aircraft and engine leasing. Core design principle: **aircraft = airframe + engines**, whose value dynamics differ fundamentally (airframes depreciate monotonically with age; engines step down at LLP replacement thresholds), so they must be modeled separately.

- **V2 (current)**: a complete, installable skill package for WorkBuddy and other `SKILL.md`-compatible agents. Five modules implemented — residual value, lease returns, split airframe/engine DCF valuation, airline credit assessment, and engine maintenance-adjusted valuation. Test baseline: 60 passed.
- **V1 (legacy)**: the original GitHub codebase with only the residual value engine; lease returns and asset valuation were still design drafts.

### Quick start (V2)

```bash
cd v2
python scripts/setup.py         # create .venv, install deps, run the full test suite (60 passed)
python src/engine_residual.py   # residual curve
python src/lease_returns.py     # lease returns: IRR / DSCR / MOIC
python src/asset_valuation.py   # airframe & engine DCF valuation
python src/airline_credit.py    # airline credit scoring, LTV/LRF adjustments
python src/engine_maintenance_valuation.py --config config/trent772b_two_engines.yaml
```

The final command generates an example two-engine report covering maintenance-adjusted CMV, freighter run-out timing, residual value, and half-life restoration budget. Lease-attached financing now supports separate bare-asset and lease-attached DCF views, actual-date debt XIRR, one-time upfront fees, mixed monthly/quarterly repayment comparison, and balloon checks. See `v2/docs/带租约发动机放款测算.md` and `v2/docs/融资租赁还款基准与逐期对比.md`. A fully fictional, sanitized workbook is included at `v2/examples/engine_lease_financing_demo.xlsx`; formal project workbooks are not published.

WorkBuddy users can install the skill directly by uploading the `v2/` folder (or a ZIP of it). See [`v2/START_HERE.md`](v2/START_HERE.md) and the bundled tutorial.

### Version comparison (V1 → V2)

| Aspect | V1 (initial) | V2 (current) |
|---|---|---|
| Form | GitHub codebase | Distributable skill package (SKILL.md + full local project) |
| Modules | Residual engine only | Five core modules plus lease-financing utilities: actual-date XIRR, upfront fees, and mixed-frequency repayment comparison |
| Residual curve | Extrapolates from current CMV with anchor-weighted average decay | Anchored to manufacture age (current age → CMV; years 15/20/25 → % of original price), log-linear interpolation, engine baseline stripped from anchors to avoid double counting |
| LLP accrual | Linear before threshold | Hard step: zero above threshold, full accrual at threshold, step size = group share × accrual intensity |
| Engine value floor | Zero | Part-out floor at 12% of half-life value, shared by residual and maintenance-adjusted valuation |
| Maintenance-adjusted value | None | Half-life anchor plus performance-restoration/LLP adjustments, freighter run-out, restoration budget and net value uplift |
| LRF calibration | 0.70%/month (inconsistent with market rent $230–250k, warning only) | 0.95%/month (≈$228k/month rent, consistent with market) |
| Credit assessment | Single score placeholder | Five airlines (Ryanair / AirAsiaX / Delta / easyJet / Lufthansa) with line-item re-computation, anchor validation, LTV/LRF credit adjustments |
| Agent integration | None | SKILL.md definition + install commands + one-shot setup script |
| Reporting | CSV output | Four Excel reports + independent valuation Word report spec (DOCX delivery) + sanitized lease-financing workbook |
| Tests | Residual engine tests | 7 test files, 60-test baseline |

### Disclaimer

Default parameters are calibrated against public industry sources (IBA, Ishka, mba Aviation, Aircraft Commerce, AerCap/Aircastle filings) to interval-level accuracy only. Trent 772B-60 engine histories and maintenance costs are case inputs, not live market quotations. Not investment advice. For educational and demonstration purposes.
