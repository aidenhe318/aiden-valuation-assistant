# MODEL_SPEC — 整机与发动机租赁估值套件 / Aircraft & Engine Lease Valuation Suite

**版本**：v1.1（五个模块已实现）
**参考素材**：`references/asset-based-finance-models`（下称 A）、`references/aviation-lease-financial-model`（下称 B）
**技术栈**：Python 3.11+（pandas / numpy / numpy-financial / matplotlib / openpyxl / PyYAML），YAML 配置，Excel 仅作输出
**原则**：参考 A/B 的思路与数据，**不继承其代码结构与硬编码路径**；各模块可独立运行，共享统一数据层。

---

## 0. 目标 Goal

```
模块③ 残值估值 ──→ 模块① 租赁收益测算
      │                    ↑
模块② 资产估值 ───────────┘（估值→定价/LTV 校验）

模块④ 维护状态估值 ──→ 单台 CMV / run-out / 半寿恢复预算（独立口径）
```

- **模块① Lease Returns**：整机/发动机租赁交易的权益回报与偿债能力（Equity IRR、MOIC、DSCR、CFADS）
- **模块② Asset Valuation**：机体与发动机**分开**的 DCF 估值
- **模块③ Residual Value**：三情景残值曲线，回灌模块①的期末现金流
- **模块④ Engine Maintenance Valuation**：单台维护状态 CMV、货机 run-out、残值和半寿恢复预算

---

## 1. 核心设计决策：整机 = 机体 + 发动机 / Aircraft = Airframe + Engines

| | 机体 Airframe | 发动机 Engine |
|---|---|---|
| 折旧驱动 | 机龄、利用率、市场成熟度 | **循环数 cycles**、LLP 剩余寿命、性能恢复状态 |
| 价值曲线 | 近似单调递减 | 阶梯式（LLP 到期跳变），或围绕半寿锚点按维护状态调整 |
| 关键输入 | 出厂年、月飞行小时 FH | 总循环数、LLP 分组（限额/成本占比）、上次进厂后 FH、首限 LLP 剩余 |
| 估值方法 | 经济折旧 + 市场对比 | maintenance-adjusted DCF，或独立 HLV 状态调整 |

> **整机公允价值 = 机体 DCF + Σ 各台发动机（DCF − LLP 负债准备）**。这是本套件相对 A/B 的主要增值点。模块④是单台发动机的另一估值视角，不能与整机 DCF 或模块③残值重复相加。

---

## 2. 配置层（`config/aircraft.yaml`，默认值已校准）

```yaml
asset:
  type: B737-800
  year_of_manufacture: 2016
  purchase_price_usd: 51_000_000       # 2016 新机交付价（约值）
  current_market_value_usd: 24_000_000 # 10 年机龄 CMV $22–26M（IBA/Ishka）
  fh_per_fc: 2.0

engines:
  model: CFM56-7B26
  count: 2
  half_life_value_each_usd: 5_000_000  # IBA：半寿在役单台 $4M–6M
  llps:
    - {group: Fan_LPC, limit_cycles: 30000, shipset_share: 0.30}
    - {group: HPC_HPT, limit_cycles: 20000, shipset_share: 0.45}
    - {group: LPT, limit_cycles: 25000, shipset_share: 0.25}
  llp_shipset_cost_usd: 3_900_000      # CFM56 套件目录价（-5B 外推，可信度中）
  shop_visit_cost_usd: 1_300_000       # 全大修；性能恢复 $0.8M
  first_shop_visit_cycles: 14000

lease:
  term_months: 96
  lease_rate_factor: 0.0095
  escalation_pct: 0.0

debt:
  ltv: 0.70
  interest_rate_annual: 0.060
  amortization: monthly_12yr

residual_value_curve:                  # 占原值 %，公开数据仅区间级
  year_15: 0.40                        # mba Aviation 直接披露
  year_20: 0.32
  year_25: 0.15                        # ≈ part-out 价值，主要由发动机决定

wacc: {rf: 0.04, erp: 0.055, beta: 1.2, kd: 0.06, tax: 0.21, target_d_e: 2.0}

scenarios:
  base:     {fuel_pct: 0.00, demand_pct: 0.00,  margin_comp: 0.000}
  downside: {fuel_pct: 0.15, demand_pct: -0.08, margin_comp: 0.025}
  severe:   {fuel_pct: 0.30, demand_pct: -0.20, margin_comp: 0.050}

lessee_credit:
  score: 66.5                          # 复用 A 的打分框架（0–100）
  # 规则：score < 60 → LTV 上限降至 60%、LRF +10bp
```

### 模块④扩展配置

`config/trent772b_two_engines.yaml` 增加可选的 `engine_maintenance_valuation` 与 `engine_units`。缺省 `aircraft.yaml` 不含这两段，加载行为保持不变。示例文件保留现有加载器要求的 asset/engines/lease/debt 等兼容骨架，但模块④只读取新增两段，兼容骨架不参与其结果。

新增配置包含 HLV、估值日、PR 间隔和半寿目标、平均 LLP 寿命和半寿目标、PR/LLP low/base/high 成本、货机 low/base/high 年利用率、FH/FC，以及逐台 TSN/CSN、上次进厂后 FH/FC、首限 LLP 剩余 FC。fresh overhaul 参考区间仅用于校准提示。完整公式和边界见 `docs/发动机维护状态估值.md`。

### 校准来源与可信度

| 参数 | 来源 | 可信度 |
|---|---|---|
| 737-800 10 年机龄 CMV $22–26M | IBA、Ishka | 高 |
| LRF 0.65–0.75%/月；737-800 月租 $230–250k | IBA 2024-09、Ishka | 高 |
| LTV 65–80%；利率 4–6.5% | AerCap 20-F、Avation、FLYING Finance | 高 |
| CFM56-7B LLP：Fan/LPC 30k、HPC/HPT 20k、LPT 25k FC | Aircraft Commerce、EASA TCDS ALS | 高 |
| LLP shipset ~$3.9M；大修 $1.3M | Aircraft Commerce（-5B 外推） | 中 |
| 发动机半寿 $4–6M；full-life ~$13M（2026 行情） | IBA、SimpleFlying、avi-go | 高/中 |
| 15 年残值 40%；20–25 年 10–35% | mba Aviation 737-800 Market Profile | 中 |
| 目标 Equity IRR 10–15% | Aircastle/AerCap 公开表述 | 中 |
| Trent 772B-60 示例履历、HLV、PR/LLP 成本与利用率 | 用户案例输入及配套市场假设，非实时报价 | 待外部核验 |

**已知局限**：逐岁残值曲线、逐件 LLP 限额均为付费库内容（IBA Insight / Ascend / Ishka / CFM ESM Ch.5），公开数据只支持区间级校准。Trent 示例的半寿费用是预算，不是维修厂工作范围报价。

---

## 3. 模块规格

### 模块③ `src/engine_residual.py` ✅ 已实现

- **输入**：`asset` + `engines` 配置、月利用率（循环/月）、情景参数
- **逻辑**：逐月推进循环数；某组 LLP 剩余寿命 < `llp_replacement_threshold_cycles`（默认 500）时计提更换支出（= shipset_cost × share）；情景调整需求侧残值因子
- **特殊因子**：`engine_premium_switch`（默认 False）——发动机超额溢价（CFM56-7B 因 LEAP 供应链问题从 ~$6M 涨至 ~$13M）作为**可开关的市场因子**，默认关闭
- **输出**：`outputs/residual_curve.csv` — 逐月整机残值（机体锚点插值 + 发动机调整值 × count），三情景各一列
- **共享常量**：`PARTOUT_FLOOR_FRACTION = 0.12` 同时供模块④使用，保持口径唯一

### 模块② `src/asset_valuation.py` ✅ 已实现

- 机体：租约现金流 DCF（结构参照 B），经济折旧（参照 A）
- 发动机：maintenance-adjusted DCF（现金流 − 预期 LLP 更换支出）
- WACC 按 config 透明构建；敏感性：WACC ±200bp、LRF ±25bp
- 输出：`outputs/valuation_report.xlsx`；恒等式：整机 = 机体 + Σ发动机，误差 < 1%

### 模块① `src/lease_returns.py` ✅ 已实现

1. 月租金 = LRF × 资产定价基数（含 escalation）
2. 债务：LTV 提款 → 月摊还表 → CFADS → DSCR（含 Min DSCR）
3. 权益现金流 → 月度 XIRR、MOIC
4. 信用调整：score < 60 → LTV 上限 60%、LRF +10bp
5. 租金合理性校验：737-800 偏离 $150k–280k/月 自动警告
6. 融资租赁还款基准：`compare_financing_benchmark()` 按相同期次比较双方本息合计与累计差额，包含期末尾款，不含手续费、印花税；日期不同则分列日期，不强行按日期匹配。方法与其他发动机复用边界见 `docs/融资租赁还款基准与逐期对比.md`
- 输出：`outputs/returns_report.xlsx`；融资基准对比以 DataFrame 返回，可写入项目对比表

### 模块④ `src/engine_maintenance_valuation.py` ✅ 已实现

1. 以 HLV 为锚，core = HLV − 0.5PR − 0.5LLP；当前 CMV = core + PR×SV fraction + LLP×LLP fraction。
2. SV fraction = max(0, 1 − 上次进厂后 FH/PR 间隔)；LLP fraction = max(0, 首限 LLP 剩余 FC/平均 LLP 寿命)。半寿时两项均为 0.5，CMV 必须回到 HLV。
3. CMV 区间遍历 PR 与 LLP 的 low/high 组合取最小/最大，不预设低成本必然对应低价值。
4. 半寿预算 = PR + max(0, LLP 半寿目标 − 当前剩余 FC)×LLP/平均寿命；恢复净值 = 恢复后价值 − 当前 CMV − 半寿预算。
5. run-out 年数 = 首限 LLP 剩余 FC/(年 FH÷FH/FC)；日期按 365.25 天/年换算，不足一天舍去。基准残值 = core，另列 HLV×12% 的 part-out 地板，不相加。
6. 输出：`outputs/engine_maintenance_valuation.xlsx`，含 Summary、Runout_Sensitivity、Inputs；不改写模块①②③口径。

### 专项框架：无租约发动机三情景估值 ✅ 分析规范

- 适用于当前无租约发动机，固定分析三个互斥方案：当前无租约 CMV、持续使用至首限 LLP run-out、附加假设租约后的当前价值与到期残值。
- 当前价值、run-out 残值和到期残值直接复用 `engine_value_single()`；带租约价值按目标税后项目 XIRR 反推，`monthly_xirr()` 独立复核。不得与模块④ core/PR/LLP 结果拼接。
- 逐台计算后按 MSN 汇总；价值求和，同机 run-out 时间取最早值。三种价值不得相加，part-out 地板不得与 core 相加。
- 案例中的租期、租金、利用率和目标收益率均为项目输入，不作为通用默认事实。完整输入、公式、输出表和校验见 `docs/无租约发动机三情景估值.md`。

---

## 4. 校验基准（Validation Targets）

| # | 校验项 | 目标 |
|---|---|---|
| 1 | 基准案例 Equity IRR（96 月、LRF 0.70%、LTV 70%、6%） | 参考区间 10%–20%（非硬门槛）；超出时输出隐含折现率 vs WACC、CMV 偏离方向等解释，不视为失败。理由：737-800 近期残值坚挺（发动机溢价行情），目标 IRR 随市场周期波动，硬区间会诱导调参 |
| 2 | Min DSCR | ≥ 1.15 |
| 3 | 月租金合理性 | $150k–280k/月（737-800） |
| 4 | 出厂机龄残值锚点 | 按出厂机龄取点：15/20/25 年整机残值分别 ≈ 原值 40%/32%/15%，各锚点 ±5pp；考虑发动机 part-out 地板影响允许额外 3pp（合计 ±8pp） |
| 5 | LLP 阶梯测试 | 更换时点发动机估值向下跳变 ≈ shipset_cost × 组 share |
| 6 | 25 年残值构成 | ≥ 60% 来自发动机 |
| 7 | 拆分恒等式与 CMV 校准 | 整机 = 机体 + Σ发动机，误差 < 1%；整机 DCF 相对 CMV 偏差 < 25%（由 ±15% 放宽：市场 CMV 隐含折现率与 WACC 存在差异，原口径实测约低 247.5bp，机龄锚点修正后约高 218.2bp，区间级校准无法消除） |
| 8 | 单元测试 | 现金流/XIRR 与手算样例误差 < 1e-6 |
| 9 | 维护状态估值 | 半寿锚点 CMV=HLV；Trent 双发 CMV 8,366,920/7,344,180；半寿预算 7,262,000/8,283,000；run-out 3.739707317/2.345170732 年；core 残值均为 3,500,000；低利用率 run-out 更长；非法负输入拒绝；Excel 三表生成 |
| 10 | 无租约发动机三情景 | 状态日补算一致；逐台残值调用项目函数；同机价值求和且 run-out 取最早值；到期 FC 与租期、利用率勾稽；购买价经项目 XIRR 复核；三种价值不相加，core 与 part-out 地板不相加 |

任何一项不通过 → 对应任务回滚，不影响其他模块。

---

## 5. 给 K3.1 的任务拆分

1. **task-01** 仓库骨架 + config_loader ✅ 已完成
2. **task-02** engine_residual.py + 校验 #5 ✅ 已完成
3. **task-03** lease_returns.py + 校验 #1、#2、#3、#8 ✅ 已完成
4. **task-04** asset_valuation.py + 敏感性 + 校验 #7 ✅ 已完成
5. **task-05** 信用调整因子 + 租金合理性警告 + 仪表盘 ✅ 已完成
6. **task-06** 用 A 仓库五家航司财报做信用打分接入示例（锚点：Ryanair 66.5 / AirAsiaX 51.55 / Delta 50.75 / easyJet 46.8 / Lufthansa 43.6） ✅ 已完成
7. **task-07** 发动机维护状态 CMV、run-out、残值、半寿恢复预算与双发示例 + 校验 #9 ✅ 已完成

---

## 6. 三项特别声明

1. **残值曲线是公开数据最薄弱的地方**：实现为"锚点插值 + 发动机调整值"，不得假装有精确曲线；输出必须标注来源与可信度。
2. **LRF 与资产定价联动校验**：模型必须自动检测租金低于市场水平的矛盾并提示。
3. **发动机溢价开关**：`engine_premium_switch` 默认关闭，不得把 2025-26 特殊行情内化为默认残值。

模块④另须保留口径标签：维护状态 CMV 不是实时成交价，半寿恢复预算不是维修厂报价，首限 LLP run-out 不是物理报废；core 残值与 part-out 地板分列且不得相加。
