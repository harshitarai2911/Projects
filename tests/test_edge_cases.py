"""Automated edge-case, reconciliation, and budget-validation test suite.

Covers all 10 mandatory edge cases from the project specification:
1. Uncategorised expenses
2. Refund transactions
3. Duplicate transactions
4. Missing transaction descriptions
5. Invalid expense amounts
6. Month-end boundary dates
7. Expenses exceeding the monthly budget
8. Expenses exactly equal to the budget
9. Transactions from different months
10. Empty CSV files
Plus full source-to-cleaned reconciliation and Power BI dataset parity.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from python.data_cleaning import clean_csv_file, clean_transactions_dataframe
from python.db_connector import (
    DEFAULT_BUDGETS,
    build_transaction_row,
    call_budget_check_procedure,
    check_oracle_connection,
    insert_transaction_oracle,
    next_transaction_id,
)
from python.expense_categorisation import categorise_transaction
from python.monthly_analysis import (
    compute_category_breakdown,
    compute_monthly_kpis,
    compute_monthly_summary,
    evaluate_budget_status,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# 1. Uncategorised expenses
def test_uncategorised_expenses_and_manual_override():
    assert categorise_transaction("Swiggy Dinner Order", "EXPENSE") == "Food"
    assert categorise_transaction("Uber Metro Ride", "EXPENSE") == "Travel"
    assert categorise_transaction("Amazon Order", "EXPENSE") == "Shopping"
    assert categorise_transaction("College Books Fee", "EXPENSE") == "Education"
    assert categorise_transaction("Electricity Recharge", "EXPENSE") == "Bills"
    assert categorise_transaction("Local Vendor QR #9981", "EXPENSE") == "Uncategorised"

    # Manual correction overrides auto-categorisation
    assert (
        categorise_transaction(
            "Local Vendor QR #9981",
            "EXPENSE",
            existing_category="Groceries",
        )
        == "Groceries"
    )


# 2. Refund transactions reduce net expenses rather than adding spending
def test_refund_reduces_net_expenses():
    raw = pd.DataFrame(
        [
            {
                "transaction_date": "2026-03-05",
                "description": "Swiggy Order",
                "amount": 500.0,
                "transaction_type": "EXPENSE",
                "payment_method": "UPI",
            },
            {
                "transaction_date": "2026-03-06",
                "description": "Swiggy Order Refund",
                "amount": 150.0,
                "transaction_type": "REFUND",
                "payment_method": "UPI",
            },
        ]
    )
    cleaned, _, report = clean_transactions_dataframe(raw)
    kpis = compute_monthly_kpis(cleaned, "2026-03", allocated_budget=1000.0)

    assert report.cleaned_gross_expense == 500.0
    assert report.cleaned_refunds == 150.0
    assert report.cleaned_net_expense == 350.0
    assert kpis.total_monthly_expenses == 350.0
    assert kpis.remaining_monthly_budget == 650.0


# 3. Duplicate transactions are removed and tracked in reconciliation
def test_duplicate_transactions_removed():
    raw = pd.DataFrame(
        [
            {
                "transaction_date": "2026-01-12",
                "description": "Zomato Lunch",
                "amount": 420.0,
                "transaction_type": "EXPENSE",
                "payment_method": "UPI",
            },
            {
                "transaction_date": "12/01/2026",
                "description": "  zomato   lunch ",
                "amount": 420.0,
                "transaction_type": "EXPENSE",
                "payment_method": "UPI",
            },
        ]
    )
    cleaned, excluded, report = clean_transactions_dataframe(raw)
    assert len(cleaned) == 1
    assert report.excluded_duplicates == 1
    assert report.reconciled_row_count_ok is True
    assert report.reconciled_net_expense_ok is True
    assert excluded.iloc[0]["exclusion_reason"] == "DUPLICATE_TRANSACTION"


# 4. Missing transaction descriptions
def test_missing_descriptions_handled_safely():
    raw = pd.DataFrame(
        [
            {
                "transaction_date": "2026-01-30",
                "description": None,
                "amount": 550.0,
                "transaction_type": "EXPENSE",
                "payment_method": "UPI",
            },
            {
                "transaction_date": "2026-01-31",
                "description": "   ",
                "amount": 250.0,
                "transaction_type": "EXPENSE",
                "payment_method": "Cash",
            },
        ]
    )
    cleaned, _, report = clean_transactions_dataframe(raw)
    assert len(cleaned) == 2
    assert report.missing_descriptions_handled == 2
    assert (cleaned["description"] == "Missing Description").all()
    assert (cleaned["category"] == "Uncategorised").all()


# 5. Invalid expense amounts
def test_invalid_amounts_excluded():
    raw = pd.DataFrame(
        [
            {"transaction_date": "2026-01-10", "description": "Valid Food", "amount": 200, "transaction_type": "EXPENSE", "payment_method": "UPI"},
            {"transaction_date": "2026-01-11", "description": "Negative", "amount": -250, "transaction_type": "EXPENSE", "payment_method": "UPI"},
            {"transaction_date": "2026-01-12", "description": "Zero", "amount": 0, "transaction_type": "EXPENSE", "payment_method": "UPI"},
            {"transaction_date": "2026-01-13", "description": "Text", "amount": "ABC", "transaction_type": "EXPENSE", "payment_method": "UPI"},
        ]
    )
    cleaned, excluded, report = clean_transactions_dataframe(raw)
    assert len(cleaned) == 1
    assert report.excluded_invalid_amounts == 3
    assert report.cleaned_net_expense == 200.0
    assert set(excluded["exclusion_reason"]) == {"INVALID_OR_NON_POSITIVE_AMOUNT"}


# 6. Month-end boundary dates
def test_month_end_boundary_dates():
    raw = pd.DataFrame(
        [
            {"transaction_date": "31/01/2026", "description": "Swiggy Jan End", "amount": 300, "transaction_type": "EXPENSE", "payment_method": "UPI"},
            {"transaction_date": "28-02-2026", "description": "Uber Feb End", "amount": 400, "transaction_type": "EXPENSE", "payment_method": "UPI"},
            {"transaction_date": "2024-02-29", "description": "Leap Year Day", "amount": 150, "transaction_type": "EXPENSE", "payment_method": "Cash"},
            {"transaction_date": "2026-03-31", "description": "Zomato Mar End", "amount": 500, "transaction_type": "EXPENSE", "payment_method": "UPI"},
        ]
    )
    cleaned, _, report = clean_transactions_dataframe(raw)
    assert report.excluded_invalid_dates == 0
    assert list(cleaned["year_month"]) == ["2024-02", "2026-01", "2026-02", "2026-03"]


# 7. Expenses exceeding monthly budget
def test_expenses_exceeding_budget():
    status, rem, util, msg = evaluate_budget_status(29649.0, 25000.0)
    assert status == "EXCEEDED"
    assert rem == -4649.0
    assert util == 118.6
    assert "breached" in msg.lower()


# 8. Expenses exactly equal to monthly budget
def test_expenses_equal_to_budget():
    status, rem, util, msg = evaluate_budget_status(22000.0, 22000.0)
    assert status == "AT_BUDGET"
    assert rem == 0.0
    assert util == 100.0
    assert "exactly equal" in msg.lower()


# 9. Transactions from different months isolated properly
def test_multi_month_isolation_and_reconciliation():
    sample_path = PROJECT_ROOT / "data" / "sample_expenses.csv"
    cleaned, _, report = clean_csv_file(sample_path)

    assert report.raw_row_count == 69
    assert report.cleaned_row_count == 64
    assert report.reconciled_row_count_ok is True
    assert report.reconciled_net_expense_ok is True
    assert report.reconciled_income_ok is True

    summary = compute_monthly_summary(cleaned, DEFAULT_BUDGETS["monthly_budgets"]).set_index("year_month")
    assert summary.loc["2026-01", "net_expenses"] == 23200.0
    assert summary.loc["2026-01", "budget_status"] == "WITHIN_BUDGET"

    assert summary.loc["2026-02", "net_expenses"] == 22000.0
    assert summary.loc["2026-02", "budget_status"] == "AT_BUDGET"

    assert summary.loc["2026-03", "net_expenses"] == 29649.0
    assert summary.loc["2026-03", "budget_status"] == "EXCEEDED"

    # Income must not inflate net expenses
    assert summary.loc["2026-01", "total_income"] == 35000.0
    assert summary.loc["2026-02", "total_income"] == 23500.0
    assert summary.loc["2026-03", "total_income"] == 27000.0


# 10. Empty CSV file handling
def test_empty_csv_files(tmp_path):
    empty_zero = tmp_path / "empty_zero.csv"
    empty_zero.write_text("", encoding="utf-8")
    cleaned_z, exc_z, rep_z = clean_csv_file(empty_zero)
    assert cleaned_z.empty
    assert exc_z.empty
    assert rep_z.is_empty_source is True

    header_only = tmp_path / "header_only.csv"
    header_only.write_text("transaction_date,description,amount,transaction_type,payment_method\n", encoding="utf-8")
    cleaned_h, exc_h, rep_h = clean_csv_file(header_only)
    assert cleaned_h.empty
    assert exc_h.empty
    assert rep_h.is_empty_source is True


def test_category_breakdown_and_powerbi_parity(tmp_path):
    cleaned_path = PROJECT_ROOT / "data" / "cleaned_expenses.csv"
    pbi_path = PROJECT_ROOT / "powerbi" / "dashboard_data.csv"
    assert cleaned_path.exists()
    assert pbi_path.exists()

    df_cleaned = pd.read_csv(cleaned_path)
    df_pbi = pd.read_csv(pbi_path)
    assert len(df_cleaned) == len(df_pbi)
    assert round(float(df_cleaned["net_expense_impact"].sum()), 2) == round(
        float(df_pbi["net_expense_impact"].sum()), 2
    )

    mar_expected = round(
        float(df_cleaned[df_cleaned["year_month"] == "2026-03"]["net_expense_impact"].sum()),
        2,
    )
    cat_mar = compute_category_breakdown(df_cleaned, "2026-03", DEFAULT_BUDGETS["category_budgets"]["2026-03"])
    assert round(float(cat_mar["net_expense"].sum()), 2) == mar_expected
    breached = cat_mar[cat_mar["budget_status"] == "EXCEEDED"]["category"].tolist()
    assert "Shopping" in breached
    assert "Education" in breached

    # Verify baseline sample_expenses.csv export parity into temp files
    tmp_clean = tmp_path / "cleaned.csv"
    tmp_pbi = tmp_path / "pbi.csv"
    clean_csv_file(PROJECT_ROOT / "data" / "sample_expenses.csv", tmp_clean, tmp_pbi)
    base_clean = pd.read_csv(tmp_clean)
    base_pbi = pd.read_csv(tmp_pbi)
    assert len(base_clean) == len(base_pbi) == 64
    assert round(float(base_clean["net_expense_impact"].sum()), 2) == 74849.0


# 12. Highest & lowest expense transaction KPIs and net balance
def test_highest_lowest_expense_and_balance():
    cleaned, _, _ = clean_csv_file(PROJECT_ROOT / "data" / "sample_expenses.csv")
    kpis = compute_monthly_kpis(cleaned, "2026-03", allocated_budget=25000.0)
    assert kpis.highest_expense_tx == 8000.0
    assert kpis.lowest_expense_tx == 450.0
    assert kpis.gross_expenses == 29999.0
    assert kpis.total_refunds == 350.0
    assert kpis.total_monthly_expenses == 29649.0
    assert kpis.net_savings == -2649.0


# 13. CRUD row builder, ID sequence, and local budget parity
def test_transaction_builder_and_budget_parity():
    cleaned, _, _ = clean_csv_file(PROJECT_ROOT / "data" / "sample_expenses.csv")
    assert next_transaction_id(cleaned) == "TXN-0065"

    row = build_transaction_row(
        transaction_id="TXN-0065",
        transaction_date="2026-03-31",
        description="Swiggy Refund",
        amount=120.0,
        transaction_type="REFUND",
        payment_method="UPI",
        category="Food",
    )
    assert row["net_expense_impact"] == -120.0
    assert row["refund_amount"] == 120.0
    assert row["income_amount"] == 0.0

    proc_res = call_budget_check_procedure(cleaned, "2026-02", 22000.0)
    assert proc_res["status"] == "AT_BUDGET"
    assert proc_res["net_expenses"] == 22000.0
    assert proc_res["total_refunds"] == 999.0


# 14. Oracle connection error handling & input validation
def test_oracle_connection_failure_and_validation():
    ok, msg = check_oracle_connection(user="FINTRACK", password="invalid_test_pw", dsn="127.0.0.1:15999/NONEXISTENT")
    assert ok is False
    assert "failed" in msg.lower() or "not" in msg.lower()

    with pytest.raises(ValueError):
        insert_transaction_oracle(
            transaction_date="2026-03-15",
            description="Bad Amount",
            amount=-50.0,
            transaction_type="EXPENSE",
            payment_method="UPI",
        )

    with pytest.raises(ValueError):
        insert_transaction_oracle(
            transaction_date="2026-03-15",
            description="Bad Type",
            amount=50.0,
            transaction_type="INVALID_TYPE",
            payment_method="UPI",
        )


# 15. Streamlit AppTest renders all 6 navigation pages with zero exceptions
def test_streamlit_app_renders_all_pages():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=20).run()
    assert not at.exception

    pages = [
        "Dashboard",
        "Expense Management",
        "CSV Upload & Categorisation",
        "Budget Management",
        "Reports & Analytics",
        "Oracle SQL & PL/SQL",
    ]
    for page_name in pages:
        at.radio[0].set_value(page_name).run()
        assert not at.exception, f"Streamlit exception on page {page_name}: {at.exception}"


# 16. Mocked Oracle CRUD, CSV batch import, and PL/SQL call verification
def test_oracle_crud_and_import_mocked(monkeypatch):
    from unittest.mock import MagicMock
    import python.db_connector as dbc

    fake_var_values = []

    class FakeVar:
        def __init__(self, val):
            self._val = val

        def getvalue(self):
            return self._val

    mock_cur = MagicMock()
    mock_cur.__enter__ = MagicMock(return_value=mock_cur)
    mock_cur.__exit__ = MagicMock(return_value=False)

    # Setup responses for _resolve_category_id_oracle, RETURNING, existing rows, COUNT(*)
    mock_cur.fetchone.side_effect = [
        (2,),       # insert: category_id for Food
        (2,),       # update: category_id for Food
        (2,),       # import: category_id for Food (TXN-NEW)
        (69,),      # import: COUNT(*)
    ]
    mock_cur.fetchall.return_value = [
        ("TXN-0001", "2026-01-01", "internship stipend", "15000.00", "INCOME"),
    ]
    mock_cur.rowcount = 1

    def make_var(_type):
        val = [70] if not fake_var_values else 0.0
        fake_var_values.append(val)
        return FakeVar(val)

    mock_cur.var.side_effect = make_var

    mock_conn = MagicMock()
    mock_conn.cursor.return_value = mock_cur

    monkeypatch.setattr(dbc, "ORACLEDB_AVAILABLE", True)
    fake_oracledb = MagicMock()
    fake_oracledb.NUMBER = "NUMBER"
    fake_oracledb.STRING = "STRING"
    fake_oracledb.connect.return_value = mock_conn
    monkeypatch.setattr(dbc, "oracledb", fake_oracledb)

    cfg = {"user": "FINTRACK", "password": "test_only_password", "dsn": "localhost:1521/FREEPDB1"}

    new_id = dbc.insert_transaction_oracle(
        "2026-03-31", "Swiggy Order", 250.0, "EXPENSE", "UPI", category="Food", oracle_config=cfg
    )
    assert new_id == 70
    assert mock_conn.commit.called

    dbc.update_transaction_oracle(
        70, "2026-03-31", "Swiggy Updated", 300.0, "EXPENSE", "UPI", category="Food", oracle_config=cfg
    )
    dbc.delete_transaction_oracle(70, oracle_config=cfg)

    import_df = pd.DataFrame(
        [
            {
                "transaction_id": "TXN-0001",
                "transaction_date": "2026-01-01",
                "description": "Internship Stipend",
                "amount": 15000.0,
                "transaction_type": "INCOME",
                "payment_method": "Net Banking",
                "category": "Income",
            },
            {
                "transaction_id": "TXN-NEW1",
                "transaction_date": "2026-03-31",
                "description": "Swiggy Bowl",
                "amount": 320.0,
                "transaction_type": "EXPENSE",
                "payment_method": "UPI",
                "category": "Food",
            },
        ]
    )
    res = dbc.import_dataframe_to_oracle(import_df, oracle_config=cfg)
    assert res == {"inserted": 1, "skipped_duplicates": 1, "total_after": 69}


# 17. Streamlit form-submit integration tests (Add, Edit, Delete confirmation, Budgets)
def test_streamlit_add_edit_delete_and_budget_forms():
    from streamlit.testing.v1 import AppTest

    cleaned_path = PROJECT_ROOT / "data" / "cleaned_expenses.csv"
    pbi_path = PROJECT_ROOT / "powerbi" / "dashboard_data.csv"
    budgets_path = PROJECT_ROOT / "data" / "budgets.json"

    orig_cleaned = cleaned_path.read_bytes()
    orig_pbi = pbi_path.read_bytes()
    orig_budgets = budgets_path.read_bytes()

    try:
        at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=20).run()
        at.radio[0].set_value("Expense Management").run()
        assert not at.exception

        # 1) Add transaction via UI form
        at.number_input[0].set_value(333.0)
        at.text_input[0].set_value("Swiggy AppTest Order")
        at.button(key="FormSubmitter:add_tx_form-Save Transaction").click().run()
        assert not at.exception
        df_after_add = pd.read_csv(cleaned_path)
        assert len(df_after_add) == 65
        added_row = df_after_add[df_after_add["description"] == "Swiggy AppTest Order"].iloc[0]
        assert added_row["category"] == "Food"
        assert float(added_row["amount"]) == 333.0

        # 2) Edit the newly added transaction
        tx_select = [sb for sb in at.selectbox if sb.label == "Select Transaction"][0]
        matching_opt = [opt for opt in tx_select.options if "Swiggy AppTest Order" in opt][0]
        tx_select.set_value(matching_opt).run()
        at.number_input[1].set_value(444.0)
        at.text_input[1].set_value("Swiggy AppTest Edited")
        at.button(key="FormSubmitter:edit_tx_form-Update Transaction").click().run()
        assert not at.exception
        df_after_edit = pd.read_csv(cleaned_path)
        edited_row = df_after_edit[df_after_edit["description"] == "Swiggy AppTest Edited"].iloc[0]
        assert float(edited_row["amount"]) == 444.0

        # 3) Attempt delete without confirmation checkbox -> blocked with warning
        tx_select = [sb for sb in at.selectbox if sb.label == "Select Transaction"][0]
        matching_opt = [opt for opt in tx_select.options if "Swiggy AppTest Edited" in opt][0]
        tx_select.set_value(matching_opt).run()
        at.button(key="FormSubmitter:edit_tx_form-Delete Transaction").click().run()
        assert len(pd.read_csv(cleaned_path)) == 65
        assert any("confirmation" in w.value.lower() for w in at.warning)

        # 4) Confirm deletion checkbox and delete -> count returns to 64
        at.checkbox[0].check().run()
        at.button(key="FormSubmitter:edit_tx_form-Delete Transaction").click().run()
        assert not at.exception
        assert len(pd.read_csv(cleaned_path)) == 64

        # 5) Budget Management form submissions
        at.radio[0].set_value("Budget Management").run()
        assert not at.exception
        at.number_input[0].set_value(26000.0)
        at.button(key="FormSubmitter:monthly_budget_form-Save Monthly Budget").click().run()
        assert not at.exception
        at.number_input[1].set_value(4200.0)
        at.button(key="FormSubmitter:cat_budget_form-Save Category Budgets").click().run()
        assert not at.exception
    finally:
        cleaned_path.write_bytes(orig_cleaned)
        pbi_path.write_bytes(orig_pbi)
        budgets_path.write_bytes(orig_budgets)
