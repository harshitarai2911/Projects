"""Data cleaning, validation, deduplication, and reconciliation pipeline.

Processes raw expense CSV files using Pandas and NumPy, standardises dates,
validates amounts, handles refunds and missing descriptions, applies automatic
categorisation, and produces a verifiable reconciliation report.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from python.expense_categorisation import (
    PAYMENT_METHODS,
    TRANSACTION_TYPES,
    categorise_transaction,
    normalize_description,
)

CLEANED_COLUMNS: List[str] = [
    "transaction_id",
    "user_id",
    "transaction_date",
    "year_month",
    "year",
    "month",
    "month_name",
    "day",
    "week_of_year",
    "description",
    "category",
    "transaction_type",
    "payment_method",
    "amount",
    "net_expense_impact",
    "income_amount",
    "refund_amount",
    "is_uncategorised",
    "is_missing_description",
]


@dataclass
class ReconciliationReport:
    """Audit summary proving cleaned totals reconcile with source data."""

    raw_row_count: int = 0
    cleaned_row_count: int = 0
    excluded_invalid_dates: int = 0
    excluded_invalid_amounts: int = 0
    excluded_duplicates: int = 0
    missing_descriptions_handled: int = 0
    uncategorised_count: int = 0
    raw_valid_gross_expense: float = 0.0
    raw_valid_refunds: float = 0.0
    raw_valid_income: float = 0.0
    excluded_duplicate_net_expense: float = 0.0
    excluded_duplicate_income: float = 0.0
    cleaned_gross_expense: float = 0.0
    cleaned_refunds: float = 0.0
    cleaned_net_expense: float = 0.0
    cleaned_income: float = 0.0
    reconciled_row_count_ok: bool = True
    reconciled_net_expense_ok: bool = True
    reconciled_income_ok: bool = True
    is_empty_source: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def parse_standard_date(value: Any) -> Optional[str]:
    """Parse common date formats into ISO YYYY-MM-DD, preserving month-end dates."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "nat", "none", "null", "na"}:
        return None

    # Try explicit unambiguous formats first
    formats = (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%d-%b-%Y",
        "%d %b %Y",
        "%d-%B-%Y",
        "%Y-%m-%d %H:%M:%S",
        "%d/%m/%Y %H:%M:%S",
        "%m/%d/%Y",
    )
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Fallback to pandas parser with dayfirst=True
    parsed = pd.to_datetime(text, errors="coerce", dayfirst=True)
    if pd.isna(parsed):
        return None
    return parsed.strftime("%Y-%m-%d")


def parse_valid_amount(value: Any) -> Optional[float]:
    """Parse and validate a positive numeric transaction amount."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    if isinstance(value, (int, float, np.integer, np.floating)):
        num = float(value)
    else:
        cleaned = str(value).strip().replace(",", "").replace("₹", "").replace("$", "")
        if not cleaned or cleaned.lower() in {"nan", "none", "null", "na"}:
            return None
        try:
            num = float(cleaned)
        except ValueError:
            return None

    if not np.isfinite(num) or num <= 0:
        return None
    return round(num, 2)


def normalize_transaction_type(raw_type: Any, description: str) -> str:
    """Normalise transaction type to EXPENSE, INCOME, or REFUND."""
    if raw_type is not None and not (isinstance(raw_type, float) and np.isnan(raw_type)):
        token = str(raw_type).strip().upper()
        if token in TRANSACTION_TYPES:
            return token
        if token in {"CREDIT", "SALARY", "DEPOSIT"}:
            return "INCOME"
        if token in {"REVERSAL", "CASHBACK", "RETURN"}:
            return "REFUND"
        if token in {"DEBIT", "SPEND", "PURCHASE"}:
            return "EXPENSE"

    desc_lower = description.lower()
    if any(kw in desc_lower for kw in ("refund", "reversal", "cashback returned")):
        return "REFUND"
    return "EXPENSE"


def normalize_payment_method(raw_method: Any) -> str:
    """Normalise payment method string to canonical casing."""
    if raw_method is None or (isinstance(raw_method, float) and np.isnan(raw_method)):
        return "Unknown"
    token = str(raw_method).strip()
    if not token or token.lower() in {"nan", "none", "null", "na"}:
        return "Unknown"

    mapping = {m.lower(): m for m in PAYMENT_METHODS}
    mapping.update(
        {
            "gpay": "UPI",
            "phonepe": "UPI",
            "paytm": "UPI",
            "bhim": "UPI",
            "card": "Debit Card",
            "credit": "Credit Card",
            "debit": "Debit Card",
            "netbanking": "Net Banking",
            "bank transfer": "Net Banking",
            "neft": "Net Banking",
            "imps": "Net Banking",
        }
    )
    return mapping.get(token.lower(), token.title())


def _empty_cleaned_dataframe() -> pd.DataFrame:
    """Return an empty DataFrame with the canonical cleaned schema."""
    return pd.DataFrame(columns=CLEANED_COLUMNS)


def clean_transactions_dataframe(
    raw_df: pd.DataFrame,
    custom_rules: Optional[Dict[str, List[str]]] = None,
    default_user_id: int = 1,
) -> Tuple[pd.DataFrame, pd.DataFrame, ReconciliationReport]:
    """Clean, validate, deduplicate, and categorise a raw transactions DataFrame.

    Returns:
        (cleaned_df, excluded_df, reconciliation_report)
    """
    report = ReconciliationReport()
    if raw_df is None or raw_df.empty:
        report.is_empty_source = True
        return _empty_cleaned_dataframe(), pd.DataFrame(columns=["row_index", "exclusion_reason", "raw_data"]), report

    df = raw_df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]

    # Map common alternative column names if encountered
    col_aliases = {
        "date": "transaction_date",
        "tx_date": "transaction_date",
        "desc": "description",
        "narration": "description",
        "particulars": "description",
        "type": "transaction_type",
        "tx_type": "transaction_type",
        "mode": "payment_method",
        "payment_mode": "payment_method",
    }
    for alias, target in col_aliases.items():
        if alias in df.columns and target not in df.columns:
            df.rename(columns={alias: target}, inplace=True)

    report.raw_row_count = int(len(df))
    excluded_rows: List[Dict[str, Any]] = []
    valid_records: List[Dict[str, Any]] = []

    for idx, row in df.iterrows():
        raw_date = row.get("transaction_date")
        parsed_date = parse_standard_date(raw_date)
        if parsed_date is None:
            report.excluded_invalid_dates += 1
            excluded_rows.append(
                {
                    "row_index": idx,
                    "exclusion_reason": "INVALID_OR_MISSING_DATE",
                    "raw_date": raw_date,
                    "raw_description": row.get("description"),
                    "raw_amount": row.get("amount"),
                    "raw_type": row.get("transaction_type"),
                }
            )
            continue

        parsed_amount = parse_valid_amount(row.get("amount"))
        if parsed_amount is None:
            report.excluded_invalid_amounts += 1
            excluded_rows.append(
                {
                    "row_index": idx,
                    "exclusion_reason": "INVALID_OR_NON_POSITIVE_AMOUNT",
                    "raw_date": raw_date,
                    "raw_description": row.get("description"),
                    "raw_amount": row.get("amount"),
                    "raw_type": row.get("transaction_type"),
                }
            )
            continue

        clean_desc = normalize_description(row.get("description"))
        is_missing_desc = clean_desc == ""
        if is_missing_desc:
            report.missing_descriptions_handled += 1
            clean_desc = "Missing Description"

        tx_type = normalize_transaction_type(row.get("transaction_type"), clean_desc)
        payment_method = normalize_payment_method(row.get("payment_method"))

        existing_cat = row.get("category")
        if is_missing_desc and (existing_cat is None or str(existing_cat).strip().lower() in {"", "nan", "none"}):
            category = "Uncategorised"
        else:
            category = categorise_transaction(
                description=clean_desc,
                transaction_type=tx_type,
                existing_category=None if pd.isna(existing_cat) else str(existing_cat),
                custom_rules=custom_rules,
            )

        raw_user_id = row.get("user_id", default_user_id)
        try:
            user_id = int(raw_user_id) if not pd.isna(raw_user_id) else default_user_id
        except (TypeError, ValueError):
            user_id = default_user_id

        raw_tx_id = row.get("transaction_id")
        tx_id = "" if pd.isna(raw_tx_id) else str(raw_tx_id).strip()

        net_impact = 0.0
        income_amt = 0.0
        refund_amt = 0.0
        if tx_type == "EXPENSE":
            net_impact = parsed_amount
            report.raw_valid_gross_expense = round(report.raw_valid_gross_expense + parsed_amount, 2)
        elif tx_type == "REFUND":
            net_impact = -parsed_amount
            refund_amt = parsed_amount
            report.raw_valid_refunds = round(report.raw_valid_refunds + parsed_amount, 2)
        elif tx_type == "INCOME":
            income_amt = parsed_amount
            report.raw_valid_income = round(report.raw_valid_income + parsed_amount, 2)

        dt_obj = datetime.strptime(parsed_date, "%Y-%m-%d")
        valid_records.append(
            {
                "transaction_id": tx_id,
                "user_id": user_id,
                "transaction_date": parsed_date,
                "year_month": dt_obj.strftime("%Y-%m"),
                "year": dt_obj.year,
                "month": dt_obj.month,
                "month_name": dt_obj.strftime("%b %Y"),
                "day": dt_obj.day,
                "week_of_year": int(dt_obj.strftime("%W")) + 1,
                "description": clean_desc,
                "category": category,
                "transaction_type": tx_type,
                "payment_method": payment_method,
                "amount": parsed_amount,
                "net_expense_impact": round(net_impact, 2),
                "income_amount": round(income_amt, 2),
                "refund_amount": round(refund_amt, 2),
                "is_uncategorised": category == "Uncategorised",
                "is_missing_description": is_missing_desc,
                "_orig_row_index": idx,
            }
        )

    if not valid_records:
        excluded_df = pd.DataFrame(excluded_rows)
        report.reconciled_row_count_ok = (
            report.raw_row_count
            == report.cleaned_row_count
            + report.excluded_invalid_dates
            + report.excluded_invalid_amounts
            + report.excluded_duplicates
        )
        return _empty_cleaned_dataframe(), excluded_df, report

    valid_df = pd.DataFrame(valid_records)

    # Deduplicate using composite business signature (preserving first occurrence)
    valid_df["_dedup_key"] = (
        valid_df["user_id"].astype(str)
        + "|"
        + valid_df["transaction_date"]
        + "|"
        + valid_df["description"].str.lower().str.strip()
        + "|"
        + valid_df["transaction_type"]
        + "|"
        + valid_df["payment_method"].str.lower()
        + "|"
        + valid_df["amount"].map(lambda x: f"{x:.2f}")
    )

    dup_mask = valid_df.duplicated(subset=["_dedup_key"], keep="first")
    duplicates_df = valid_df[dup_mask]
    for _, dup_row in duplicates_df.iterrows():
        report.excluded_duplicates += 1
        report.excluded_duplicate_net_expense = round(
            report.excluded_duplicate_net_expense + float(dup_row["net_expense_impact"]), 2
        )
        report.excluded_duplicate_income = round(
            report.excluded_duplicate_income + float(dup_row["income_amount"]), 2
        )
        excluded_rows.append(
            {
                "row_index": dup_row["_orig_row_index"],
                "exclusion_reason": "DUPLICATE_TRANSACTION",
                "raw_date": dup_row["transaction_date"],
                "raw_description": dup_row["description"],
                "raw_amount": dup_row["amount"],
                "raw_type": dup_row["transaction_type"],
            }
        )

    cleaned_df = valid_df[~dup_mask].drop(columns=["_dedup_key", "_orig_row_index"]).copy()
    cleaned_df.sort_values(by=["transaction_date", "description"], ascending=[True, True], inplace=True)
    cleaned_df.reset_index(drop=True, inplace=True)

    # Assign sequential IDs where missing or duplicated
    seen_ids = set()
    assigned_ids: List[str] = []
    seq = 1
    for tx_id in cleaned_df["transaction_id"]:
        if tx_id and tx_id not in seen_ids:
            seen_ids.add(tx_id)
            assigned_ids.append(tx_id)
        else:
            while f"TXN-{seq:04d}" in seen_ids:
                seq += 1
            new_id = f"TXN-{seq:04d}"
            seen_ids.add(new_id)
            assigned_ids.append(new_id)
            seq += 1
    cleaned_df["transaction_id"] = assigned_ids
    cleaned_df = cleaned_df[CLEANED_COLUMNS]

    # Compute final reconciliation metrics
    report.cleaned_row_count = int(len(cleaned_df))
    report.uncategorised_count = int((cleaned_df["category"] == "Uncategorised").sum())

    expense_rows = cleaned_df[cleaned_df["transaction_type"] == "EXPENSE"]
    refund_rows = cleaned_df[cleaned_df["transaction_type"] == "REFUND"]
    income_rows = cleaned_df[cleaned_df["transaction_type"] == "INCOME"]

    report.cleaned_gross_expense = round(float(expense_rows["amount"].sum()), 2)
    report.cleaned_refunds = round(float(refund_rows["amount"].sum()), 2)
    report.cleaned_net_expense = round(float(cleaned_df["net_expense_impact"].sum()), 2)
    report.cleaned_income = round(float(income_rows["amount"].sum()), 2)

    expected_net_expense = round(
        (report.raw_valid_gross_expense - report.raw_valid_refunds) - report.excluded_duplicate_net_expense, 2
    )
    expected_income = round(report.raw_valid_income - report.excluded_duplicate_income, 2)

    report.reconciled_row_count_ok = (
        report.raw_row_count
        == report.cleaned_row_count
        + report.excluded_invalid_dates
        + report.excluded_invalid_amounts
        + report.excluded_duplicates
    )
    report.reconciled_net_expense_ok = abs(report.cleaned_net_expense - expected_net_expense) < 0.01
    report.reconciled_income_ok = abs(report.cleaned_income - expected_income) < 0.01

    excluded_df = pd.DataFrame(excluded_rows)
    return cleaned_df, excluded_df, report


def clean_csv_file(
    input_path: str | Path,
    output_path: Optional[str | Path] = None,
    powerbi_output_path: Optional[str | Path] = None,
    custom_rules: Optional[Dict[str, List[str]]] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, ReconciliationReport]:
    """Load a raw CSV file, run cleaning & categorisation, and optionally export results."""
    path = Path(input_path)
    if not path.exists():
        raise FileNotFoundError(f"Input CSV not found: {path}")

    if path.stat().st_size == 0:
        report = ReconciliationReport(is_empty_source=True)
        empty_df = _empty_cleaned_dataframe()
        if output_path:
            empty_df.to_csv(output_path, index=False)
        if powerbi_output_path:
            empty_df.to_csv(powerbi_output_path, index=False)
        return empty_df, pd.DataFrame(columns=["row_index", "exclusion_reason"]), report

    try:
        raw_df = pd.read_csv(path)
    except pd.errors.EmptyDataError:
        report = ReconciliationReport(is_empty_source=True)
        empty_df = _empty_cleaned_dataframe()
        if output_path:
            empty_df.to_csv(output_path, index=False)
        return empty_df, pd.DataFrame(columns=["row_index", "exclusion_reason"]), report

    cleaned_df, excluded_df, report = clean_transactions_dataframe(raw_df, custom_rules=custom_rules)

    if output_path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        cleaned_df.to_csv(out, index=False)

    if powerbi_output_path:
        pbi_out = Path(powerbi_output_path)
        pbi_out.parent.mkdir(parents=True, exist_ok=True)
        cleaned_df.to_csv(pbi_out, index=False)

    return cleaned_df, excluded_df, report
