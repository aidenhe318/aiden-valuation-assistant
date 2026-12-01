"""带租约发动机放款测算：费用、实际日期收益率与混合频率对比。"""

from __future__ import annotations

from datetime import date
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from lease_financing import (  # noqa: E402
    actual_date_xirr,
    actual_date_xnpv,
    build_upfront_fee_terms,
    compare_mixed_frequency_repayments,
)


class TestUpfrontFeeTerms:
    def test_fee_is_charged_once_and_amortized_only_over_financing_term(self):
        terms = build_upfront_fee_terms(
            loan_amount=5_000_000.0,
            misc_fee_rate=0.01,
            term_months=36,
            tax_rate=0.25,
        )

        assert terms.misc_fee == pytest.approx(50_000.0)
        assert terms.net_drawdown == pytest.approx(4_950_000.0)
        assert terms.monthly_amortization == pytest.approx(50_000.0 / 36)
        assert terms.total_amortization == pytest.approx(50_000.0)
        assert terms.total_tax_shield == pytest.approx(12_500.0)
        assert terms.month0_amortization == 0.0

    def test_rejects_duplicate_or_invalid_fee_inputs(self):
        with pytest.raises(ValueError, match="费率"):
            build_upfront_fee_terms(5_000_000.0, 1.0, 36, 0.25)
        with pytest.raises(ValueError, match="期限"):
            build_upfront_fee_terms(5_000_000.0, 0.01, 0, 0.25)


class TestActualDateXirr:
    def test_one_year_cash_flow_has_ten_percent_annual_return(self):
        dates = [date(2025, 1, 1), date(2026, 1, 1)]
        cash_flows = [-100_000.0, 110_000.0]

        result = actual_date_xirr(cash_flows, dates)

        assert result == pytest.approx(0.10, abs=1e-10)
        assert actual_date_xnpv(result, cash_flows, dates) == pytest.approx(0.0, abs=1e-6)

    def test_rejects_multiple_real_roots_instead_of_returning_one_arbitrarily(self):
        dates = [date(2024, 1, 1), date(2025, 1, 1), date(2026, 1, 1)]

        with pytest.raises(ValueError, match="多个"):
            actual_date_xirr([-100.0, 230.0, -132.0], dates)

    def test_rejects_non_increasing_dates(self):
        with pytest.raises(ValueError, match="递增"):
            actual_date_xirr([-100.0, 110.0], [date(2026, 1, 1), date(2026, 1, 1)])


class TestMixedFrequencyComparison:
    def test_quarterly_payments_stay_on_quarter_rows_and_use_three_month_difference(self):
        our_schedule = pd.DataFrame({"debt_service": [100.0] * 6}, index=range(1, 7))

        result = compare_mixed_frequency_repayments(
            our_schedule,
            lessor_debt_service=[330.0, 360.0],
            frequency_months=3,
        )

        assert result["our_monthly_debt_service"].tolist() == [100.0] * 6
        assert result["lessor_period"].iloc[[2, 5]].tolist() == [1.0, 2.0]
        assert result["lessor_period"].iloc[[0, 1, 3, 4]].isna().all()
        assert result["lessor_debt_service"].iloc[2] == 330.0
        assert result["lessor_debt_service"].iloc[5] == 360.0
        assert result["difference_lessor_minus_our_window"].iloc[2] == pytest.approx(30.0)
        assert result["difference_lessor_minus_our_window"].iloc[5] == pytest.approx(60.0)
        assert result["difference_lessor_minus_our_window"].iloc[[0, 1, 3, 4]].isna().all()

    def test_rejects_forced_alignment_when_period_counts_do_not_match(self):
        our_schedule = pd.DataFrame({"debt_service": [100.0] * 4}, index=range(1, 5))

        with pytest.raises(ValueError, match="期次"):
            compare_mixed_frequency_repayments(our_schedule, [330.0, 360.0], 3)
