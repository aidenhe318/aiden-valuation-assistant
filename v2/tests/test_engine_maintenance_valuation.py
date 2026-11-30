"""发动机维护状态估值：独立手算基准与边界测试。"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from config_loader import ConfigError, EngineUnitConfig, load_config  # noqa: E402
from engine_maintenance_valuation import (  # noqa: E402
    calculate_engine_valuation,
    calculate_runout_sensitivity,
    write_excel_report,
)
from engine_residual import PARTOUT_FLOOR_FRACTION  # noqa: E402


@pytest.fixture(scope="module")
def suite_cfg():
    path = Path(__file__).resolve().parent.parent / "config" / "trent772b_two_engines.yaml"
    return load_config(path)


@pytest.fixture(scope="module")
def maintenance_cfg(suite_cfg):
    return suite_cfg.engine_maintenance_valuation


@pytest.fixture(scope="module")
def results(suite_cfg):
    return [
        calculate_engine_valuation(unit, suite_cfg.engine_maintenance_valuation)
        for unit in suite_cfg.engine_units
    ]


def test_optional_fields_absent_from_default():
    cfg = load_config()
    assert cfg.engine_maintenance_valuation is None
    assert cfg.engine_units == []


def test_half_life_anchor(maintenance_cfg):
    unit = EngineUnitConfig(
        engine_id="half-life",
        tsn_fh=30_000.0,
        csn_fc=8_000.0,
        shop_visit_fh=12_500.0,
        shop_visit_fc=4_000.0,
        llp_remaining_fc=5_000.0,
    )
    result = calculate_engine_valuation(unit, maintenance_cfg)
    assert result.cmv_usd == pytest.approx(11_000_000)
    assert result.maintenance_value_gap_usd == pytest.approx(0)


def test_current_market_values(results):
    assert results[0].cmv_usd == pytest.approx(8_366_920)
    assert results[1].cmv_usd == pytest.approx(7_344_180)
    assert results[0].maintenance_value_gap_usd == pytest.approx(2_633_080)
    assert results[1].maintenance_value_gap_usd == pytest.approx(3_655_820)


def test_current_market_value_ranges(results):
    assert results[0].cmv_low_usd == pytest.approx(7_914_520)
    assert results[0].cmv_high_usd == pytest.approx(8_967_752)
    assert results[1].cmv_low_usd == pytest.approx(6_687_580)
    assert results[1].cmv_high_usd == pytest.approx(8_149_908)
    for result in results:
        assert result.cmv_low_usd <= result.cmv_usd <= result.cmv_high_usd


def test_half_life_restoration_budgets(results):
    expected = [
        (7_262_000, 4_809_600, 7_714_400),
        (8_283_000, 5_626_400, 8_939_600),
    ]
    for result, (base, low, high) in zip(results, expected):
        assert result.half_life_budget_usd == pytest.approx(base)
        assert result.half_life_budget_low_usd == pytest.approx(low)
        assert result.half_life_budget_high_usd == pytest.approx(high)


def test_runout_dates_and_residuals(results):
    assert results[0].runout_years == pytest.approx(3.739707317)
    assert results[1].runout_years == pytest.approx(2.345170732)
    assert results[0].runout_date == date(2030, 8, 26)
    assert results[1].runout_date == date(2029, 4, 4)
    for result in results:
        assert result.runout_residual_usd == pytest.approx(3_500_000)
        assert result.partout_floor_usd == pytest.approx(1_320_000)
        assert result.partout_floor_usd == pytest.approx(
            11_000_000 * PARTOUT_FLOOR_FRACTION
        )


def test_utilization_sensitivity_order(suite_cfg):
    expected = [
        (5.110933333, 3.739707317, 2.555466667),
        (3.205066667, 2.345170732, 1.602533333),
    ]
    for unit, values in zip(suite_cfg.engine_units, expected):
        sensitivity = calculate_runout_sensitivity(
            unit, suite_cfg.engine_maintenance_valuation
        )
        assert sensitivity["low"] == pytest.approx(values[0])
        assert sensitivity["base"] == pytest.approx(values[1])
        assert sensitivity["high"] == pytest.approx(values[2])
        assert sensitivity["low"] > sensitivity["base"] > sensitivity["high"]


def test_restoration_net_value(results):
    for result in results:
        assert result.restored_value_usd == pytest.approx(13_500_000)
    assert results[0].net_value_after_budget_usd == pytest.approx(-2_128_920)
    assert results[1].net_value_after_budget_usd == pytest.approx(-2_127_180)


def test_zero_remaining_life_clamps_value_and_runout(maintenance_cfg):
    unit = EngineUnitConfig(
        engine_id="runout",
        tsn_fh=50_000.0,
        csn_fc=15_000.0,
        shop_visit_fh=30_000.0,
        shop_visit_fc=9_000.0,
        llp_remaining_fc=0.0,
    )
    result = calculate_engine_valuation(unit, maintenance_cfg)
    assert result.cmv_usd == pytest.approx(3_500_000)
    assert result.runout_years == 0
    assert result.runout_date == maintenance_cfg.valuation_date
    assert result.half_life_budget_usd == pytest.approx(10_000_000)


def test_no_llp_deficit_excludes_llp_replacement(maintenance_cfg):
    unit = EngineUnitConfig(
        engine_id="full-llp",
        tsn_fh=10_000.0,
        csn_fc=2_000.0,
        shop_visit_fh=0.0,
        shop_visit_fc=0.0,
        llp_remaining_fc=10_000.0,
    )
    result = calculate_engine_valuation(unit, maintenance_cfg)
    assert result.llp_deficit_fc == 0
    assert result.half_life_budget_usd == pytest.approx(5_000_000)
    assert result.cmv_usd == pytest.approx(18_500_000)


def test_invalid_unit_rejected(maintenance_cfg):
    unit = EngineUnitConfig(
        engine_id="bad",
        tsn_fh=1_000.0,
        csn_fc=500.0,
        shop_visit_fh=100.0,
        shop_visit_fc=50.0,
        llp_remaining_fc=-1.0,
    )
    with pytest.raises(ConfigError, match="llp_remaining_fc"):
        calculate_engine_valuation(unit, maintenance_cfg)


def test_excel_report_generated(suite_cfg, results, tmp_path):
    output = tmp_path / "engine_maintenance_valuation.xlsx"
    write_excel_report(results, suite_cfg.engine_maintenance_valuation, output)
    assert output.exists()
    workbook = load_workbook(output, data_only=True)
    assert {"Summary", "Runout_Sensitivity", "Inputs"}.issubset(workbook.sheetnames)
    summary = workbook["Summary"]
    assert summary["B4"].value == pytest.approx(8_366_920)
    assert summary["C4"].value == pytest.approx(7_344_180)
    assert summary.row_dimensions[1].height == 24.5
    assert summary.row_dimensions[3].height == 18.5
    assert summary["A4"].font.name == "Microsoft YaHei"
    assert summary["A4"].font.size == 10
    assert summary["A3"].font.size == 11
    for sheet in workbook.worksheets:
        assert sheet.freeze_panes is None
        assert sheet.auto_filter.ref is None
        for row in sheet.iter_rows():
            for cell in row:
                if cell.value is not None:
                    assert cell.alignment.horizontal == "center"
                    assert cell.alignment.vertical == "center"
                    assert cell.alignment.wrap_text is True
