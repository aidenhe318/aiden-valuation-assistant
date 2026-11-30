"""发动机维护状态估值：当前市场价值、run-out 与半寿恢复预算。

以半寿市场价值（HLV）为锚，将性能恢复和 LLP 剩余寿命分别线性调整：

    core = HLV - 0.5 × PR - 0.5 × LLP
    CMV = core + PR × max(0, 1 - 上次进厂后 FH / PR 间隔)
              + LLP × max(0, 首限 LLP 剩余 FC / 平均 LLP 寿命)

半寿恢复预算 = PR + max(0, LLP 半寿目标 FC - 当前剩余 FC) × LLP / 平均寿命。
run-out 仅表示首限 LLP 在指定利用率下耗尽的时间，不等于整台发动机物理报废；
基准期末残值采用 core，同时单列项目共用的 part-out 地板。

本模块是维护状态调整的市场价值模型，不修改租赁收益、整机 DCF 或原残值曲线口径。
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import product
from pathlib import Path
from typing import Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from config_loader import (
    REPO_ROOT,
    ConfigError,
    EngineUnitConfig,
    MaintenanceValuationConfig,
    load_config,
    validate_engine_unit,
)
from engine_residual import PARTOUT_FLOOR_FRACTION


@dataclass(frozen=True)
class EngineMaintenanceValuationResult:
    """单台发动机维护状态估值结果，金额均为美元。"""

    engine_id: str
    core_value_usd: float
    shop_visit_fraction: float
    llp_fraction: float
    cmv_usd: float
    cmv_low_usd: float
    cmv_high_usd: float
    maintenance_value_gap_usd: float
    llp_deficit_fc: float
    half_life_budget_usd: float
    half_life_budget_low_usd: float
    half_life_budget_high_usd: float
    runout_years: float
    runout_date: date
    runout_residual_usd: float
    partout_floor_usd: float
    restored_value_usd: float
    value_uplift_usd: float
    net_value_after_budget_usd: float


def _core_value(cfg: MaintenanceValuationConfig) -> float:
    return (cfg.half_life_value_usd
            - 0.5 * cfg.performance_restoration_cost_usd["base"]
            - 0.5 * cfg.llp_shipset_cost_usd["base"])


def _cmv_for_costs(
    unit: EngineUnitConfig,
    cfg: MaintenanceValuationConfig,
    pr_cost: float,
    llp_cost: float,
) -> float:
    sv_fraction = max(
        0.0, 1.0 - unit.shop_visit_fh / cfg.performance_restoration_interval_fh
    )
    llp_fraction = max(0.0, unit.llp_remaining_fc / cfg.average_llp_life_fc)
    return (cfg.half_life_value_usd
            + pr_cost * (sv_fraction - 0.5)
            + llp_cost * (llp_fraction - 0.5))


def calculate_runout_sensitivity(
    unit: EngineUnitConfig,
    cfg: MaintenanceValuationConfig,
) -> dict[str, float]:
    """返回低/基准/高年利用率下的首限 LLP 耗尽年数。"""
    validate_engine_unit(unit)
    return {
        scenario: unit.llp_remaining_fc / (annual_fh / cfg.fh_per_fc)
        for scenario, annual_fh in cfg.freighter_annual_utilization_fh.items()
        if scenario in {"low", "base", "high"}
    }


def calculate_engine_valuation(
    unit: EngineUnitConfig,
    cfg: MaintenanceValuationConfig,
) -> EngineMaintenanceValuationResult:
    """计算单台发动机当前价值、半寿恢复预算和基准 run-out。"""
    validate_engine_unit(unit)
    core = _core_value(cfg)
    pr = cfg.performance_restoration_cost_usd
    llp = cfg.llp_shipset_cost_usd
    sv_fraction = max(
        0.0, 1.0 - unit.shop_visit_fh / cfg.performance_restoration_interval_fh
    )
    llp_fraction = max(0.0, unit.llp_remaining_fc / cfg.average_llp_life_fc)
    cmv = _cmv_for_costs(unit, cfg, pr["base"], llp["base"])
    cmv_candidates = [
        _cmv_for_costs(unit, cfg, pr_cost, llp_cost)
        for pr_cost, llp_cost in product(
            (pr["low"], pr["high"]), (llp["low"], llp["high"])
        )
    ]

    llp_deficit = max(0.0, cfg.llp_half_life_fc - unit.llp_remaining_fc)
    budget = {
        scenario: pr[scenario] + llp_deficit * llp[scenario] / cfg.average_llp_life_fc
        for scenario in ("low", "base", "high")
    }
    runout_years = calculate_runout_sensitivity(unit, cfg)["base"]
    # 与 Excel 日期序列一致：不足一天的部分舍去，不向最近一天四舍五入。
    runout_date = cfg.valuation_date + timedelta(days=int(runout_years * 365.25))
    restored_value = core + pr["base"] + 0.5 * llp["base"]
    value_uplift = restored_value - cmv

    return EngineMaintenanceValuationResult(
        engine_id=unit.engine_id,
        core_value_usd=core,
        shop_visit_fraction=sv_fraction,
        llp_fraction=llp_fraction,
        cmv_usd=cmv,
        cmv_low_usd=min(cmv_candidates),
        cmv_high_usd=max(cmv_candidates),
        maintenance_value_gap_usd=cfg.half_life_value_usd - cmv,
        llp_deficit_fc=llp_deficit,
        half_life_budget_usd=budget["base"],
        half_life_budget_low_usd=budget["low"],
        half_life_budget_high_usd=budget["high"],
        runout_years=runout_years,
        runout_date=runout_date,
        runout_residual_usd=core,
        partout_floor_usd=cfg.half_life_value_usd * PARTOUT_FLOOR_FRACTION,
        restored_value_usd=restored_value,
        value_uplift_usd=value_uplift,
        net_value_after_budget_usd=value_uplift - budget["base"],
    )


def _style_sheet(sheet, widths: tuple[float, ...]) -> None:
    sheet.freeze_panes = "A4"
    for cell in sheet[3]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(horizontal="center")
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width


def write_excel_report(
    results: Sequence[EngineMaintenanceValuationResult],
    cfg: MaintenanceValuationConfig,
    output_path: str | Path,
) -> Path:
    """将实际计算结果写入 Summary、Runout_Sensitivity 和 Inputs 工作表。"""
    if not results:
        raise ValueError("至少需要一个发动机估值结果才能生成报告")
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    summary["A1"] = f"{cfg.model} 发动机维护状态估值"
    summary["A1"].font = Font(bold=True, size=14)
    summary["A2"] = "估值日"
    summary["B2"] = cfg.valuation_date
    summary["B2"].number_format = "yyyy-mm-dd"
    headers = ["指标（USD，另有注明除外）"] + [r.engine_id for r in results]
    summary.append(headers)
    metrics = [
        ("当前市场价值 CMV", "cmv_usd", "#,##0"),
        ("CMV 下限", "cmv_low_usd", "#,##0"),
        ("CMV 上限", "cmv_high_usd", "#,##0"),
        ("半寿维修价值缺口", "maintenance_value_gap_usd", "#,##0"),
        ("半寿恢复预算—基准", "half_life_budget_usd", "#,##0"),
        ("半寿恢复预算—低", "half_life_budget_low_usd", "#,##0"),
        ("半寿恢复预算—高", "half_life_budget_high_usd", "#,##0"),
        ("基准 run-out 年数", "runout_years", "0.00"),
        ("基准 run-out 日期", "runout_date", "yyyy-mm-dd"),
        ("run-out 基准残值", "runout_residual_usd", "#,##0"),
        ("part-out 价值地板", "partout_floor_usd", "#,##0"),
        ("半寿恢复后价值", "restored_value_usd", "#,##0"),
        ("恢复带来的价值增量", "value_uplift_usd", "#,##0"),
        ("恢复价值增量－恢复预算", "net_value_after_budget_usd", "#,##0"),
    ]
    for label, attribute, number_format in metrics:
        summary.append([label] + [getattr(result, attribute) for result in results])
        row = summary.max_row
        for cell in summary[row][1:]:
            cell.number_format = number_format
    _style_sheet(summary, (34, *(18 for _ in results)))

    sensitivity = workbook.create_sheet("Runout_Sensitivity")
    sensitivity["A1"] = "货机利用率敏感性：首限 LLP run-out 年数"
    sensitivity["A2"] = "低/高指年利用率，低利用率对应更长 run-out 时间"
    sensitivity.append(["年利用率情景"] + [r.engine_id for r in results])
    for scenario, label in (("low", "低"), ("base", "基准"), ("high", "高")):
        annual_fh = cfg.freighter_annual_utilization_fh[scenario]
        # run-out 与年利用率成反比，FH/FC 在比值中抵消。
        base_annual_fh = cfg.freighter_annual_utilization_fh["base"]
        sensitivity.append([
            f"{label}（{annual_fh:,.0f} FH/年）",
            *[r.runout_years * base_annual_fh / annual_fh for r in results],
        ])
        for cell in sensitivity[sensitivity.max_row][1:]:
            cell.number_format = "0.00"
    _style_sheet(sensitivity, (28, *(18 for _ in results)))

    inputs = workbook.create_sheet("Inputs")
    inputs["A1"] = "模型输入与口径"
    inputs["A2"] = "金额均为 USD/台；本报告不是正式评估意见"
    inputs.append(["参数", "数值", "说明"])
    input_rows = [
        ("半寿市场价值 HLV", cfg.half_life_value_usd, "当前市场价值锚点"),
        ("性能恢复间隔 FH", cfg.performance_restoration_interval_fh, "SV 状态分母"),
        ("性能恢复半寿目标 FH", cfg.performance_restoration_half_life_fh, "HLV 对应状态"),
        ("平均 LLP 寿命 FC", cfg.average_llp_life_fc, "LLP 状态分母"),
        ("LLP 半寿目标 FC", cfg.llp_half_life_fc, "恢复预算目标"),
        ("FH/FC", cfg.fh_per_fc, "货机利用率换算"),
        ("性能恢复成本 low/base/high", str(cfg.performance_restoration_cost_usd), "预算与 CMV 区间"),
        ("LLP shipset 成本 low/base/high", str(cfg.llp_shipset_cost_usd), "预算与 CMV 区间"),
        ("part-out 地板比例", PARTOUT_FLOOR_FRACTION, "复用 engine_residual.py"),
        ("fresh overhaul 参考区间", str(cfg.fresh_overhaul_reference_usd), "仅校准，不直接参与 CMV"),
        ("核心公式", "core + PR×SV fraction + LLP×LLP fraction", "core=HLV-0.5PR-0.5LLP"),
        ("run-out 残值", "core", "另列 part-out 地板，不将二者相加"),
        ("恢复净值", "恢复后价值-CMV-恢复预算", "未计税、交易费、停场损失和资金时间价值"),
    ]
    for row in input_rows:
        inputs.append(list(row))
    _style_sheet(inputs, (36, 52, 50))
    inputs.freeze_panes = "A4"
    inputs.auto_filter.ref = f"A3:C{inputs.max_row}"

    workbook.save(output)
    return output


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/trent772b_two_engines.yaml",
                        help="仓库内 YAML 配置路径")
    args = parser.parse_args(argv)
    suite = load_config(args.config)
    cfg = suite.engine_maintenance_valuation
    if cfg is None or not suite.engine_units:
        raise ConfigError("配置必须包含 engine_maintenance_valuation 和非空 engine_units")
    results = [calculate_engine_valuation(unit, cfg) for unit in suite.engine_units]
    output = write_excel_report(
        results, cfg, REPO_ROOT / suite.output.dir / "engine_maintenance_valuation.xlsx"
    )
    for result in results:
        print(f"{result.engine_id}: CMV=${result.cmv_usd:,.0f}; "
              f"半寿预算=${result.half_life_budget_usd:,.0f}; "
              f"run-out={result.runout_years:.2f} 年 ({result.runout_date}); "
              f"残值=${result.runout_residual_usd:,.0f}")
    print(f"报告已生成: {output}")


if __name__ == "__main__":
    main()
