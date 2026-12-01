"""带租约发动机放款测算的通用融资工具。

只包含可复用方法，不含任何项目、交易对手、人员或发动机编号。
金额单位由调用方统一确定；实际日期 XIRR 按 365 天折算。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Sequence

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class UpfrontFeeTerms:
    """放款前单项杂费及其摊销结果。"""

    loan_amount: float
    misc_fee_rate: float
    misc_fee: float
    net_drawdown: float
    month0_amortization: float
    monthly_amortization: float
    total_amortization: float
    total_tax_shield: float


def build_upfront_fee_terms(
    loan_amount: float,
    misc_fee_rate: float,
    term_months: int,
    tax_rate: float,
) -> UpfrontFeeTerms:
    """计算放款前杂费、净放款和第1—N期摊销，禁止第0期重复摊销。"""
    if not np.isfinite(loan_amount) or loan_amount <= 0.0:
        raise ValueError("贷款金额必须为正数")
    if not np.isfinite(misc_fee_rate) or not 0.0 <= misc_fee_rate < 1.0:
        raise ValueError("杂费费率必须在0（含）至1（不含）之间")
    if term_months <= 0:
        raise ValueError("融资期限必须为正")
    if not np.isfinite(tax_rate) or not 0.0 <= tax_rate <= 1.0:
        raise ValueError("税率必须在0至1之间")

    misc_fee = float(loan_amount * misc_fee_rate)
    monthly_amortization = misc_fee / term_months
    return UpfrontFeeTerms(
        loan_amount=float(loan_amount),
        misc_fee_rate=float(misc_fee_rate),
        misc_fee=misc_fee,
        net_drawdown=float(loan_amount - misc_fee),
        month0_amortization=0.0,
        monthly_amortization=monthly_amortization,
        total_amortization=monthly_amortization * term_months,
        total_tax_shield=misc_fee * tax_rate,
    )


def _coerce_dates(dates: Sequence[date | datetime]) -> list[date]:
    result = [value.date() if isinstance(value, datetime) else value for value in dates]
    if any(not isinstance(value, date) for value in result):
        raise ValueError("日期必须为date或datetime")
    if any(current <= previous for previous, current in zip(result, result[1:])):
        raise ValueError("实际日期必须严格递增")
    return result


def _validate_cash_flows(cash_flows: Sequence[float], dates: Sequence[date | datetime]) -> tuple[np.ndarray, list[date]]:
    values = np.asarray(cash_flows, dtype=float)
    if values.ndim != 1 or len(values) < 2 or len(values) != len(dates):
        raise ValueError("现金流与日期必须为一维等长序列，且至少两期")
    if not np.isfinite(values).all():
        raise ValueError("现金流必须为有限数值")
    if not ((values > 0.0).any() and (values < 0.0).any()):
        raise ValueError("现金流必须同时包含正负值")
    return values, _coerce_dates(dates)


def actual_date_xnpv(
    rate: float,
    cash_flows: Sequence[float],
    dates: Sequence[date | datetime],
) -> float:
    """按实际日期/365计算净现值，与Excel XNPV口径一致。"""
    if not np.isfinite(rate) or rate <= -1.0:
        raise ValueError("折现率必须大于-100%")
    values, actual_dates = _validate_cash_flows(cash_flows, dates)
    first_date = actual_dates[0]
    return float(sum(
        value / (1.0 + rate) ** ((current - first_date).days / 365.0)
        for value, current in zip(values, actual_dates)
    ))


def actual_date_xirr(
    cash_flows: Sequence[float],
    dates: Sequence[date | datetime],
) -> float:
    """扫描全部实根后返回唯一实际日期XIRR；多根或无根时直接报错。"""
    values, actual_dates = _validate_cash_flows(cash_flows, dates)
    grid = [
        -0.9999, -0.99, -0.95, -0.9, -0.75, -0.5, -0.25, 0.0,
        0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0,
    ]

    def npv(rate: float) -> float:
        first_date = actual_dates[0]
        return float(sum(
            value / (1.0 + rate) ** ((current - first_date).days / 365.0)
            for value, current in zip(values, actual_dates)
        ))

    roots: list[float] = []
    for lower, upper in zip(grid, grid[1:]):
        lower_value, upper_value = npv(lower), npv(upper)
        if not (np.isfinite(lower_value) and np.isfinite(upper_value)):
            continue
        if lower_value * upper_value > 0.0:
            continue
        left, right = lower, upper
        for _ in range(200):
            middle = (left + right) / 2.0
            middle_value = npv(middle)
            if abs(middle_value) < 1e-7 or right - left < 1e-13:
                break
            if lower_value * middle_value <= 0.0:
                right = middle
            else:
                left, lower_value = middle, middle_value
        root = (left + right) / 2.0
        if not roots or abs(root - roots[-1]) > 1e-7:
            roots.append(root)

    if len(roots) != 1:
        raise ValueError(f"实际日期XIRR必须存在唯一实根；当前为{len(roots)}个，存在多个实根或无实根")
    return roots[0]


def compare_mixed_frequency_repayments(
    our_schedule: pd.DataFrame,
    lessor_debt_service: Sequence[float],
    frequency_months: int = 3,
) -> pd.DataFrame:
    """保留我方月度现金流，仅在每个融资方付款月填入其本息。

    差额方向为“融资方当期本息 − 我方同一付款窗口的月度本息合计”。
    空白月份不填0，避免被误读为融资方当月应收款为零。
    """
    if "debt_service" not in our_schedule.columns:
        raise ValueError("我方摊还表必须包含debt_service列")
    if frequency_months <= 0:
        raise ValueError("付款频率必须为正")
    benchmark = np.asarray(lessor_debt_service, dtype=float)
    if benchmark.ndim != 1 or len(benchmark) * frequency_months != len(our_schedule):
        raise ValueError("双方期次与付款频率不匹配")
    our_values = our_schedule["debt_service"].to_numpy(dtype=float)
    if not np.isfinite(our_values).all() or not np.isfinite(benchmark).all():
        raise ValueError("双方本息必须为有限数值")
    if (our_values < 0.0).any() or (benchmark < 0.0).any():
        raise ValueError("双方本息不能为负")

    result = our_schedule[["debt_service"]].copy().rename(
        columns={"debt_service": "our_monthly_debt_service"}
    )
    result["lessor_period"] = np.nan
    result["lessor_debt_service"] = np.nan
    result["difference_lessor_minus_our_window"] = np.nan
    for index, payment in enumerate(benchmark, start=1):
        window_end = index * frequency_months
        window_start = window_end - frequency_months
        result.iloc[window_end - 1, result.columns.get_loc("lessor_period")] = float(index)
        result.iloc[window_end - 1, result.columns.get_loc("lessor_debt_service")] = payment
        result.iloc[
            window_end - 1,
            result.columns.get_loc("difference_lessor_minus_our_window"),
        ] = payment - float(our_values[window_start:window_end].sum())
    return result
