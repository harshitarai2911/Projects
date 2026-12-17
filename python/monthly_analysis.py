"""Monthly expense analysis, KPI computation, and budget breach evaluation.

Provides deterministic financial calculations matching the Oracle SQL views
(`VW_MONTHLY_EXPENSE_SUMMARY`, `VW_BUDGET_MONITORING`, `VW_CATEGORY_EXPENSE_SUMMARY`)
and PL/SQL procedures (`SP_GET_MONTHLY_BUDGET_STATUS`, `SP_CHECK_MONTHLY_BUDGET`).
"""

from __future__ import annotations

import calendar
from dataclasses import asdict, dataclass
from typing import Dict, Optional

import numpy as np
import pandas as pd


@dataclass
class MonthlyKPIs:
    year_month: str
    total_monthly_expenses: float
    gross_expenses: float
    total_refunds: float
    total_income: float
    net_savings: float
    allocated_budget: float
    remaining_monthly_budget: float
    average_daily_spending: float
    days_in_month: int
    highest_spending_category: str
    highest_spending_amount: float
    highest_expense_tx: float
    lowest_expense_tx: float
    transaction_count: int
    expense_tx_count: int
    refund_tx_count: int
    income_tx_count: int
    budget_utilisation_pct: float
    budget_status: str
    alert_message: str

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def days_in_year_month(year_month: str) -> int:
    """Return calendar days in YYYY-MM (defaults to 30 if unparseable)."""
    try:
        year_str, month_str = year_month.split("-")
        return calendar.monthrange(int(year_str), int(month_str))[1]
    except Exception:
        return 30


def evaluate_budget_status(net_expenses: float, allocated_budget: float) -> tuple[str, float, float, str]:
    """Evaluate budget status with exact parity to Oracle PL/SQL SP_GET_MONTHLY_BUDGET_STATUS.

    Returns:
        (status, remaining_budget, utilisation_pct, alert_message)
        status is one of: NO_BUDGET_SET, WITHIN_BUDGET, AT_BUDGET, EXCEEDED
    """
    net_exp = round(float(net_expenses), 2)
    budget = round(float(allocated_budget), 2)

    if budget <= 0:
        return (
            "NO_BUDGET_SET",
            0.0,
            0.0,
            "No monthly budget allocated for this period.",
        )

    remaining = round(budget - net_exp, 2)
    utilisation = round((net_exp / budget) * 100.0, 2)

    if net_exp > budget:
        excess = round(net_exp - budget, 2)
        return (
            "EXCEEDED",
            remaining,
            utilisation,
            f"Budget breached by {excess:,.2f} ({utilisation:.1f}% utilised).",
        )
    if abs(net_exp - budget) < 0.01:
        return (
            "AT_BUDGET",
            0.0,
            100.0,
            "Monthly expenses are exactly equal to the allocated budget (100.0%).",
        )
    if utilisation >= 85.0:
        return (
            "WITHIN_BUDGET",
            remaining,
            utilisation,
            f"Approaching budget limit: {utilisation:.1f}% utilised, {remaining:,.2f} remaining.",
        )
    return (
        "WITHIN_BUDGET",
        remaining,
        utilisation,
        f"Budget on track: {utilisation:.1f}% utilised, {remaining:,.2f} remaining.",
    )


def compute_monthly_kpis(
    df: pd.DataFrame,
    year_month: str,
    allocated_budget: float = 0.0,
) -> MonthlyKPIs:
    """Compute all dashboard KPIs for a selected YYYY-MM period."""
    days = days_in_year_month(year_month)
    if df is None or df.empty:
        status, remaining, util, msg = evaluate_budget_status(0.0, allocated_budget)
        return MonthlyKPIs(
            year_month=year_month,
            total_monthly_expenses=0.0,
            gross_expenses=0.0,
            total_refunds=0.0,
            total_income=0.0,
            net_savings=0.0,
            allocated_budget=round(float(allocated_budget), 2),
            remaining_monthly_budget=remaining,
            average_daily_spending=0.0,
            days_in_month=days,
            highest_spending_category="N/A",
            highest_spending_amount=0.0,
            highest_expense_tx=0.0,
            lowest_expense_tx=0.0,
            transaction_count=0,
            expense_tx_count=0,
            refund_tx_count=0,
            income_tx_count=0,
            budget_utilisation_pct=util,
            budget_status=status,
            alert_message=msg,
        )

    month_df = df[df["year_month"] == year_month].copy()
    if month_df.empty:
        status, remaining, util, msg = evaluate_budget_status(0.0, allocated_budget)
        return MonthlyKPIs(
            year_month=year_month,
            total_monthly_expenses=0.0,
            gross_expenses=0.0,
            total_refunds=0.0,
            total_income=0.0,
            net_savings=0.0,
            allocated_budget=round(float(allocated_budget), 2),
            remaining_monthly_budget=remaining,
            average_daily_spending=0.0,
            days_in_month=days,
            highest_spending_category="N/A",
            highest_spending_amount=0.0,
            highest_expense_tx=0.0,
            lowest_expense_tx=0.0,
            transaction_count=0,
            expense_tx_count=0,
            refund_tx_count=0,
            income_tx_count=0,
            budget_utilisation_pct=util,
            budget_status=status,
            alert_message=msg,
        )

    exp_df = month_df[month_df["transaction_type"] == "EXPENSE"]
    ref_df = month_df[month_df["transaction_type"] == "REFUND"]
    inc_df = month_df[month_df["transaction_type"] == "INCOME"]

    gross_expenses = round(float(exp_df["amount"].sum()), 2)
    total_refunds = round(float(ref_df["amount"].sum()), 2)
    net_expenses = round(float(month_df["net_expense_impact"].sum()), 2)
    total_income = round(float(inc_df["amount"].sum()), 2)
    net_savings = round(total_income - net_expenses, 2)
    avg_daily = round(net_expenses / days, 2) if days > 0 else 0.0
    highest_tx = round(float(exp_df["amount"].max()), 2) if not exp_df.empty else 0.0
    lowest_tx = round(float(exp_df["amount"].min()), 2) if not exp_df.empty else 0.0

    # Highest spending category based on net expenses (EXPENSE - REFUND)
    non_income = month_df[month_df["transaction_type"] != "INCOME"]
    if not non_income.empty:
        cat_totals = non_income.groupby("category", as_index=False)["net_expense_impact"].sum()
        cat_totals = cat_totals.sort_values(by="net_expense_impact", ascending=False)
        top_row = cat_totals.iloc[0]
        if float(top_row["net_expense_impact"]) > 0:
            highest_cat = str(top_row["category"])
            highest_amt = round(float(top_row["net_expense_impact"]), 2)
        else:
            highest_cat = "N/A"
            highest_amt = 0.0
    else:
        highest_cat = "N/A"
        highest_amt = 0.0

    status, remaining, util, msg = evaluate_budget_status(net_expenses, allocated_budget)

    return MonthlyKPIs(
        year_month=year_month,
        total_monthly_expenses=net_expenses,
        gross_expenses=gross_expenses,
        total_refunds=total_refunds,
        total_income=total_income,
        net_savings=net_savings,
        allocated_budget=round(float(allocated_budget), 2),
        remaining_monthly_budget=remaining,
        average_daily_spending=avg_daily,
        days_in_month=days,
        highest_spending_category=highest_cat,
        highest_spending_amount=highest_amt,
        highest_expense_tx=highest_tx,
        lowest_expense_tx=lowest_tx,
        transaction_count=int(len(month_df)),
        expense_tx_count=int(len(exp_df)),
        refund_tx_count=int(len(ref_df)),
        income_tx_count=int(len(inc_df)),
        budget_utilisation_pct=util,
        budget_status=status,
        alert_message=msg,
    )


def compute_monthly_summary(
    df: pd.DataFrame,
    monthly_budgets: Optional[Dict[str, float]] = None,
) -> pd.DataFrame:
    """Aggregate monthly totals across all months in the dataset."""
    cols = [
        "year_month",
        "month_name",
        "gross_expenses",
        "total_refunds",
        "net_expenses",
        "total_income",
        "net_savings",
        "allocated_budget",
        "remaining_budget",
        "budget_utilisation_pct",
        "budget_status",
        "transaction_count",
    ]
    if df is None or df.empty:
        return pd.DataFrame(columns=cols)

    budgets = monthly_budgets or {}
    rows = []
    for ym, grp in df.groupby("year_month", sort=True):
        alloc = float(budgets.get(ym, 0.0))
        kpis = compute_monthly_kpis(grp, ym, alloc)
        month_name = str(grp["month_name"].iloc[0]) if "month_name" in grp.columns else ym
        rows.append(
            {
                "year_month": ym,
                "month_name": month_name,
                "gross_expenses": kpis.gross_expenses,
                "total_refunds": kpis.total_refunds,
                "net_expenses": kpis.total_monthly_expenses,
                "total_income": kpis.total_income,
                "net_savings": kpis.net_savings,
                "allocated_budget": kpis.allocated_budget,
                "remaining_budget": kpis.remaining_monthly_budget,
                "budget_utilisation_pct": kpis.budget_utilisation_pct,
                "budget_status": kpis.budget_status,
                "transaction_count": kpis.transaction_count,
            }
        )
    return pd.DataFrame(rows, columns=cols)


def compute_category_breakdown(
    df: pd.DataFrame,
    year_month: Optional[str] = None,
    category_budgets: Optional[Dict[str, float]] = None,
) -> pd.DataFrame:
    """Compute category-wise spending, share %, and budget breach status."""
    cols = [
        "category",
        "gross_expense",
        "refund_amount",
        "net_expense",
        "share_pct",
        "transaction_count",
        "allocated_budget",
        "remaining_budget",
        "utilisation_pct",
        "budget_status",
    ]
    if df is None or df.empty:
        return pd.DataFrame(columns=cols)

    work = df[df["transaction_type"] != "INCOME"].copy()
    if year_month:
        work = work[work["year_month"] == year_month]

    if work.empty:
        return pd.DataFrame(columns=cols)

    grouped = work.groupby("category", as_index=False).agg(
        gross_expense=("amount", lambda s: round(float(s[work.loc[s.index, "transaction_type"] == "EXPENSE"].sum()), 2)),
        refund_amount=("refund_amount", "sum"),
        net_expense=("net_expense_impact", "sum"),
        transaction_count=("transaction_id", "count"),
    )

    total_positive_net = float(grouped[grouped["net_expense"] > 0]["net_expense"].sum())
    cat_budgets = category_budgets or {}

    records = []
    for _, row in grouped.iterrows():
        cat = str(row["category"])
        net_exp = round(float(row["net_expense"]), 2)
        alloc = round(float(cat_budgets.get(cat, 0.0)), 2)
        share = round((net_exp / total_positive_net) * 100.0, 2) if total_positive_net > 0 and net_exp > 0 else 0.0
        status, rem, util, _ = evaluate_budget_status(net_exp, alloc)
        records.append(
            {
                "category": cat,
                "gross_expense": round(float(row["gross_expense"]), 2),
                "refund_amount": round(float(row["refund_amount"]), 2),
                "net_expense": net_exp,
                "share_pct": share,
                "transaction_count": int(row["transaction_count"]),
                "allocated_budget": alloc,
                "remaining_budget": rem,
                "utilisation_pct": util,
                "budget_status": status,
            }
        )

    out = pd.DataFrame(records, columns=cols)
    out.sort_values(by="net_expense", ascending=False, inplace=True)
    out.reset_index(drop=True, inplace=True)
    return out


def compute_payment_method_breakdown(df: pd.DataFrame, year_month: Optional[str] = None) -> pd.DataFrame:
    """Compute spending distribution across payment methods."""
    cols = ["payment_method", "net_expense", "transaction_count", "share_pct"]
    if df is None or df.empty:
        return pd.DataFrame(columns=cols)

    work = df[df["transaction_type"] != "INCOME"].copy()
    if year_month:
        work = work[work["year_month"] == year_month]
    if work.empty:
        return pd.DataFrame(columns=cols)

    grp = work.groupby("payment_method", as_index=False).agg(
        net_expense=("net_expense_impact", "sum"),
        transaction_count=("transaction_id", "count"),
    )
    total = float(grp[grp["net_expense"] > 0]["net_expense"].sum())
    grp["net_expense"] = grp["net_expense"].round(2)
    grp["share_pct"] = np.where(
        (total > 0) & (grp["net_expense"] > 0),
        (grp["net_expense"] / total * 100.0).round(2),
        0.0,
    )
    grp.sort_values(by="net_expense", ascending=False, inplace=True)
    grp.reset_index(drop=True, inplace=True)
    return grp
