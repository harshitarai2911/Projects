"""Database persistence & Oracle connector for FINTRACK.

Supports two execution modes:
1. Oracle Database Mode (`oracledb`): Connects securely using environment
   variables (`ORACLE_USER`, `ORACLE_PASSWORD`, `ORACLE_DSN`) or session
   credentials, reading/writing to the live FINTRACK schema (`APP_USERS`,
   `CATEGORIES`, `TRANSACTIONS`, `MONTHLY_BUDGETS`, `CATEGORY_BUDGETS`,
   `BUDGET_ALERTS`, views, and PL/SQL procedures).
2. Local Persistence Mode (fallback): Uses cleaned CSV + JSON budget store in
   `data/` when Oracle credentials are not configured, maintaining identical
   financial calculations and schema semantics.
"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Generator, Optional, Tuple

import pandas as pd

from python.data_cleaning import CLEANED_COLUMNS, clean_csv_file
from python.expense_categorisation import TRANSACTION_TYPES, categorise_transaction
from python.monthly_analysis import evaluate_budget_status

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

try:
    import oracledb  # type: ignore

    ORACLEDB_AVAILABLE = True
except ImportError:
    oracledb = None
    ORACLEDB_AVAILABLE = False

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
POWERBI_DIR = BASE_DIR / "powerbi"
SAMPLE_CSV_PATH = DATA_DIR / "sample_expenses.csv"
CLEANED_CSV_PATH = DATA_DIR / "cleaned_expenses.csv"
BUDGETS_JSON_PATH = DATA_DIR / "budgets.json"
POWERBI_CSV_PATH = POWERBI_DIR / "dashboard_data.csv"

DEFAULT_BUDGETS: Dict[str, Any] = {
    "monthly_budgets": {
        "2026-01": 30000.0,
        "2026-02": 22000.0,
        "2026-03": 25000.0,
    },
    "category_budgets": {
        "2026-01": {
            "Food": 4500.0,
            "Groceries": 3500.0,
            "Travel": 2500.0,
            "Shopping": 4000.0,
            "Education": 3000.0,
            "Healthcare": 1500.0,
            "Entertainment": 1500.0,
            "Bills": 2500.0,
            "Rent": 8000.0,
            "Others": 1000.0,
        },
        "2026-02": {
            "Food": 4000.0,
            "Groceries": 2500.0,
            "Travel": 2000.0,
            "Shopping": 2500.0,
            "Education": 2000.0,
            "Healthcare": 1000.0,
            "Entertainment": 1000.0,
            "Bills": 2000.0,
            "Rent": 8000.0,
            "Others": 1000.0,
        },
        "2026-03": {
            "Food": 4000.0,
            "Groceries": 3000.0,
            "Travel": 2500.0,
            "Shopping": 3500.0,
            "Education": 2500.0,
            "Healthcare": 1500.0,
            "Entertainment": 1500.0,
            "Bills": 2200.0,
            "Rent": 8000.0,
            "Others": 1000.0,
        },
    },
}


# ---------------------------------------------------------------------------
# Local CSV / JSON Persistence Helpers
# ---------------------------------------------------------------------------
def ensure_initial_data() -> None:
    """Ensure cleaned CSV, Power BI CSV, and default budgets JSON exist on first launch."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    POWERBI_DIR.mkdir(parents=True, exist_ok=True)

    if not BUDGETS_JSON_PATH.exists():
        BUDGETS_JSON_PATH.write_text(json.dumps(DEFAULT_BUDGETS, indent=2), encoding="utf-8")

    if not CLEANED_CSV_PATH.exists() and SAMPLE_CSV_PATH.exists():
        clean_csv_file(
            SAMPLE_CSV_PATH,
            output_path=CLEANED_CSV_PATH,
            powerbi_output_path=POWERBI_CSV_PATH,
        )


def load_transactions() -> pd.DataFrame:
    """Load the active cleaned transactions dataset from local CSV."""
    ensure_initial_data()
    if not CLEANED_CSV_PATH.exists():
        return pd.DataFrame(columns=CLEANED_COLUMNS)
    df = pd.read_csv(CLEANED_CSV_PATH)
    for col in CLEANED_COLUMNS:
        if col not in df.columns:
            df[col] = None
    return df[CLEANED_COLUMNS]


def save_transactions(df: pd.DataFrame) -> None:
    """Persist updated transactions to cleaned_expenses.csv and powerbi/dashboard_data.csv."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    POWERBI_DIR.mkdir(parents=True, exist_ok=True)
    ordered = df[CLEANED_COLUMNS].sort_values(by=["transaction_date", "transaction_id"]).reset_index(drop=True)
    ordered.to_csv(CLEANED_CSV_PATH, index=False)
    ordered.to_csv(POWERBI_CSV_PATH, index=False)


def load_budgets() -> Dict[str, Any]:
    """Load monthly and category budgets from local JSON store."""
    ensure_initial_data()
    if not BUDGETS_JSON_PATH.exists():
        return json.loads(json.dumps(DEFAULT_BUDGETS))
    return json.loads(BUDGETS_JSON_PATH.read_text(encoding="utf-8"))


def save_budgets(budgets: Dict[str, Any]) -> None:
    """Save monthly and category budgets to local JSON store."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BUDGETS_JSON_PATH.write_text(json.dumps(budgets, indent=2), encoding="utf-8")


def build_transaction_row(
    transaction_id: str,
    transaction_date: str,
    description: str,
    amount: float,
    transaction_type: str,
    payment_method: str,
    category: Optional[str] = None,
    user_id: int = 1,
) -> Dict[str, Any]:
    """Construct a validated, schema-compliant transaction record."""
    dt_obj = datetime.strptime(transaction_date, "%Y-%m-%d")
    tx_type = transaction_type.strip().upper()
    clean_desc = description.strip() or "Missing Description"
    resolved_category = category.strip() if category else ""
    if not resolved_category or resolved_category == "Auto":
        resolved_category = categorise_transaction(clean_desc, tx_type)

    amt = round(float(amount), 2)
    net_impact = amt if tx_type == "EXPENSE" else (-amt if tx_type == "REFUND" else 0.0)
    income_amt = amt if tx_type == "INCOME" else 0.0
    refund_amt = amt if tx_type == "REFUND" else 0.0

    return {
        "transaction_id": transaction_id,
        "user_id": int(user_id),
        "transaction_date": transaction_date,
        "year_month": dt_obj.strftime("%Y-%m"),
        "year": dt_obj.year,
        "month": dt_obj.month,
        "month_name": dt_obj.strftime("%b %Y"),
        "day": dt_obj.day,
        "week_of_year": int(dt_obj.strftime("%W")) + 1,
        "description": clean_desc,
        "category": resolved_category,
        "transaction_type": tx_type,
        "payment_method": payment_method,
        "amount": amt,
        "net_expense_impact": round(net_impact, 2),
        "income_amount": round(income_amt, 2),
        "refund_amount": round(refund_amt, 2),
        "is_uncategorised": resolved_category == "Uncategorised",
        "is_missing_description": clean_desc == "Missing Description",
    }


def next_transaction_id(df: pd.DataFrame) -> str:
    """Generate next sequential TXN-XXXX identifier."""
    if df.empty or "transaction_id" not in df.columns:
        return "TXN-0001"
    nums = []
    for val in df["transaction_id"].astype(str):
        if val.startswith("TXN-"):
            try:
                nums.append(int(val.split("-")[1]))
            except ValueError:
                continue
    nxt = (max(nums) + 1) if nums else (len(df) + 1)
    return f"TXN-{nxt:04d}"


# ---------------------------------------------------------------------------
# Oracle Database Connection & CRUD Integration (`FINTRACK` Schema)
# ---------------------------------------------------------------------------
def resolve_oracle_config(oracle_config: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Resolve Oracle connection configuration from explicit dict or environment variables."""
    cfg = oracle_config or {}
    return {
        "user": (cfg.get("user") or os.getenv("ORACLE_USER", "FINTRACK")).strip(),
        "password": cfg.get("password") or os.getenv("ORACLE_PASSWORD", ""),
        "dsn": (cfg.get("dsn") or os.getenv("ORACLE_DSN", "localhost:1521/FREEPDB1")).strip(),
    }


def is_oracle_configured(oracle_config: Optional[Dict[str, str]] = None) -> bool:
    """Return True when `oracledb` is installed and connection credentials are present."""
    cfg = resolve_oracle_config(oracle_config)
    return bool(ORACLEDB_AVAILABLE and cfg["user"] and cfg["password"] and cfg["dsn"])


@contextmanager
def get_oracle_connection(
    oracle_config: Optional[Dict[str, str]] = None,
) -> Generator[Any, None, None]:
    """Context manager opening and cleanly closing an Oracle DB connection."""
    if not ORACLEDB_AVAILABLE:
        raise RuntimeError("Python `oracledb` driver is not installed.")
    cfg = resolve_oracle_config(oracle_config)
    if not (cfg["user"] and cfg["password"] and cfg["dsn"]):
        raise ValueError("Oracle connection credentials (`ORACLE_USER`, `ORACLE_PASSWORD`, `ORACLE_DSN`) are missing.")

    conn = oracledb.connect(user=cfg["user"], password=cfg["password"], dsn=cfg["dsn"])
    try:
        yield conn
    finally:
        conn.close()


def check_oracle_connection(
    user: Optional[str] = None,
    password: Optional[str] = None,
    dsn: Optional[str] = None,
) -> Tuple[bool, str]:
    """Verify whether Oracle Database is reachable using supplied or environment credentials."""
    if not ORACLEDB_AVAILABLE:
        return False, "Python `oracledb` driver is not installed. Running in Local Persistence Mode."

    cfg = resolve_oracle_config(
        {"user": user or "", "password": password or "", "dsn": dsn or ""}
        if any([user, password, dsn])
        else None
    )
    if not (cfg["user"] and cfg["password"] and cfg["dsn"]):
        return False, "Oracle credentials (`ORACLE_PASSWORD`) are not configured. Running in Local Persistence Mode."

    try:
        with get_oracle_connection(cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL")
                pdb_name = cur.fetchone()[0]
        return True, f"Connected to Oracle Database ({cfg['dsn']} | PDB: {pdb_name})."
    except Exception as exc:
        return False, f"Oracle connection failed: {exc}"


def _resolve_category_id_oracle(cur: Any, user_id: int, category_name: str, tx_type: str) -> int:
    """Resolve CATEGORY_ID for `(user_id, category_name)`; raise clear error if unknown."""
    # Map 'Income' seamlessly if user only has 'Salary' or vice versa
    cur.execute(
        "SELECT CATEGORY_ID FROM CATEGORIES WHERE USER_ID = :uid AND LOWER(CATEGORY_NAME) = LOWER(:cname)",
        {"uid": user_id, "cname": category_name.strip()},
    )
    row = cur.fetchone()
    if row:
        return int(row[0])

    if tx_type == "INCOME":
        cur.execute(
            "SELECT CATEGORY_ID FROM CATEGORIES WHERE USER_ID = :uid AND CATEGORY_TYPE = 'INCOME' ORDER BY CATEGORY_ID FETCH FIRST 1 ROWS ONLY",
            {"uid": user_id},
        )
        row = cur.fetchone()
        if row:
            return int(row[0])

    raise ValueError(f"Category '{category_name}' does not exist in Oracle CATEGORIES for USER_ID={user_id}.")


def fetch_transactions_oracle(
    user_id: int = 1,
    oracle_config: Optional[Dict[str, str]] = None,
) -> pd.DataFrame:
    """Fetch all transactions from Oracle VW_POWERBI_TRANSACTIONS normalized to CLEANED_COLUMNS."""
    with get_oracle_connection(oracle_config) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    TRANSACTION_ID,
                    SOURCE_TXN_ID,
                    USER_ID,
                    TO_CHAR(TRANSACTION_DATE, 'YYYY-MM-DD') AS TRANSACTION_DATE,
                    TRANSACTION_MONTH,
                    YEAR,
                    MONTH,
                    MONTH_NAME,
                    DAY,
                    WEEK_OF_YEAR,
                    NVL(DESCRIPTION, 'Missing Description') AS DESCRIPTION,
                    CATEGORY_NAME,
                    TRANSACTION_TYPE,
                    NVL(PAYMENT_METHOD, 'Unknown') AS PAYMENT_METHOD,
                    AMOUNT,
                    NET_EXPENSE_IMPACT,
                    INCOME_AMOUNT,
                    REFUND_AMOUNT
                FROM VW_POWERBI_TRANSACTIONS
                WHERE USER_ID = :uid
                ORDER BY TRANSACTION_DATE, TRANSACTION_ID
                """,
                {"uid": user_id},
            )
            rows = cur.fetchall()

    if not rows:
        df_empty = pd.DataFrame(columns=CLEANED_COLUMNS + ["oracle_transaction_id"])
        return df_empty

    records = []
    for r in rows:
        ora_id = int(r[0])
        src_id = str(r[1]) if r[1] else f"ORA-{ora_id:04d}"
        desc = str(r[10])
        cat = str(r[11])
        records.append(
            {
                "transaction_id": src_id,
                "oracle_transaction_id": ora_id,
                "user_id": int(r[2]),
                "transaction_date": str(r[3]),
                "year_month": str(r[4]),
                "year": int(r[5]),
                "month": int(r[6]),
                "month_name": str(r[7]),
                "day": int(r[8]),
                "week_of_year": int(r[9]),
                "description": desc,
                "category": cat,
                "transaction_type": str(r[12]),
                "payment_method": str(r[13]),
                "amount": round(float(r[14]), 2),
                "net_expense_impact": round(float(r[15]), 2),
                "income_amount": round(float(r[16]), 2),
                "refund_amount": round(float(r[17]), 2),
                "is_uncategorised": cat == "Uncategorised",
                "is_missing_description": desc == "Missing Description",
            }
        )
    return pd.DataFrame(records)


def insert_transaction_oracle(
    transaction_date: str,
    description: str,
    amount: float,
    transaction_type: str,
    payment_method: str,
    category: Optional[str] = None,
    source_txn_id: Optional[str] = None,
    user_id: int = 1,
    oracle_config: Optional[Dict[str, str]] = None,
) -> int:
    """Validate and insert a single transaction into Oracle FINTRACK.TRANSACTIONS."""
    amt = round(float(amount), 2)
    if amt <= 0:
        raise ValueError("Transaction amount must be strictly greater than zero.")
    tx_type = transaction_type.strip().upper()
    if tx_type not in TRANSACTION_TYPES:
        raise ValueError(f"Invalid transaction_type '{tx_type}'. Must be EXPENSE, INCOME, or REFUND.")

    clean_desc = (description or "").strip() or "Missing Description"
    resolved_cat = (category or "").strip()
    if not resolved_cat or resolved_cat == "Auto":
        resolved_cat = categorise_transaction(clean_desc, tx_type)

    with get_oracle_connection(oracle_config) as conn:
        try:
            with conn.cursor() as cur:
                cat_id = _resolve_category_id_oracle(cur, user_id, resolved_cat, tx_type)
                out_id = cur.var(oracledb.NUMBER)
                cur.execute(
                    """
                    INSERT INTO TRANSACTIONS (
                        USER_ID, CATEGORY_ID, AMOUNT, TRANSACTION_TYPE,
                        DESCRIPTION, TRANSACTION_DATE, SOURCE_TXN_ID, PAYMENT_METHOD
                    ) VALUES (
                        :uid, :cid, :amt, :tx_type,
                        :descr, TO_DATE(:tx_date, 'YYYY-MM-DD'), :src_id, :pm
                    )
                    RETURNING TRANSACTION_ID INTO :out_id
                    """,
                    {
                        "uid": user_id,
                        "cid": cat_id,
                        "amt": amt,
                        "tx_type": tx_type,
                        "descr": clean_desc,
                        "tx_date": transaction_date,
                        "src_id": source_txn_id,
                        "pm": payment_method or "Unknown",
                        "out_id": out_id,
                    },
                )
                new_id = int(out_id.getvalue()[0])
            conn.commit()
            return new_id
        except Exception:
            conn.rollback()
            raise


def update_transaction_oracle(
    oracle_transaction_id: int,
    transaction_date: str,
    description: str,
    amount: float,
    transaction_type: str,
    payment_method: str,
    category: str,
    user_id: int = 1,
    oracle_config: Optional[Dict[str, str]] = None,
) -> None:
    """Update an existing transaction in Oracle FINTRACK.TRANSACTIONS."""
    amt = round(float(amount), 2)
    if amt <= 0:
        raise ValueError("Transaction amount must be strictly greater than zero.")
    tx_type = transaction_type.strip().upper()
    if tx_type not in TRANSACTION_TYPES:
        raise ValueError(f"Invalid transaction_type '{tx_type}'.")

    clean_desc = (description or "").strip() or "Missing Description"
    with get_oracle_connection(oracle_config) as conn:
        try:
            with conn.cursor() as cur:
                cat_id = _resolve_category_id_oracle(cur, user_id, category, tx_type)
                cur.execute(
                    """
                    UPDATE TRANSACTIONS
                    SET CATEGORY_ID = :cid,
                        AMOUNT = :amt,
                        TRANSACTION_TYPE = :tx_type,
                        DESCRIPTION = :descr,
                        TRANSACTION_DATE = TO_DATE(:tx_date, 'YYYY-MM-DD'),
                        PAYMENT_METHOD = :pm
                    WHERE TRANSACTION_ID = :tid AND USER_ID = :uid
                    """,
                    {
                        "cid": cat_id,
                        "amt": amt,
                        "tx_type": tx_type,
                        "descr": clean_desc,
                        "tx_date": transaction_date,
                        "pm": payment_method or "Unknown",
                        "tid": int(oracle_transaction_id),
                        "uid": user_id,
                    },
                )
                if cur.rowcount == 0:
                    raise ValueError(f"Transaction ID {oracle_transaction_id} not found for USER_ID={user_id}.")
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def delete_transaction_oracle(
    oracle_transaction_id: int,
    user_id: int = 1,
    oracle_config: Optional[Dict[str, str]] = None,
) -> None:
    """Delete an existing transaction in Oracle FINTRACK.TRANSACTIONS."""
    with get_oracle_connection(oracle_config) as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM TRANSACTIONS WHERE TRANSACTION_ID = :tid AND USER_ID = :uid",
                    {"tid": int(oracle_transaction_id), "uid": user_id},
                )
                if cur.rowcount == 0:
                    raise ValueError(f"Transaction ID {oracle_transaction_id} not found for USER_ID={user_id}.")
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def import_dataframe_to_oracle(
    df: pd.DataFrame,
    user_id: int = 1,
    oracle_config: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Safely batch-import a cleaned DataFrame into Oracle with duplicate prevention and rollback."""
    if df is None or df.empty:
        return {"inserted": 0, "skipped_duplicates": 0, "total_after": 0}

    with get_oracle_connection(oracle_config) as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT SOURCE_TXN_ID,
                           TO_CHAR(TRANSACTION_DATE, 'YYYY-MM-DD'),
                           LOWER(TRIM(NVL(DESCRIPTION, 'Missing Description'))),
                           ROUND(AMOUNT, 2),
                           TRANSACTION_TYPE
                    FROM TRANSACTIONS
                    WHERE USER_ID = :uid
                    """,
                    {"uid": user_id},
                )
                existing_rows = cur.fetchall()
                existing_src_ids = {str(r[0]) for r in existing_rows if r[0]}
                existing_sigs = {
                    (str(r[1]), str(r[2]), f"{float(r[3]):.2f}", str(r[4])) for r in existing_rows
                }

                inserted = 0
                skipped = 0
                for _, row in df.iterrows():
                    src_id = str(row.get("transaction_id") or "").strip() or None
                    tx_date = str(row["transaction_date"]).strip()
                    desc = str(row["description"]).strip() or "Missing Description"
                    amt = round(float(row["amount"]), 2)
                    tx_type = str(row["transaction_type"]).strip().upper()
                    pm = str(row.get("payment_method") or "Unknown").strip()
                    cat = str(row["category"]).strip()

                    sig = (tx_date, desc.lower(), f"{amt:.2f}", tx_type)
                    if (src_id and src_id in existing_src_ids) or (sig in existing_sigs):
                        skipped += 1
                        continue

                    cat_id = _resolve_category_id_oracle(cur, user_id, cat, tx_type)
                    cur.execute(
                        """
                        INSERT INTO TRANSACTIONS (
                            USER_ID, CATEGORY_ID, AMOUNT, TRANSACTION_TYPE,
                            DESCRIPTION, TRANSACTION_DATE, SOURCE_TXN_ID, PAYMENT_METHOD
                        ) VALUES (
                            :uid, :cid, :amt, :tx_type,
                            :descr, TO_DATE(:tx_date, 'YYYY-MM-DD'), :src_id, :pm
                        )
                        """,
                        {
                            "uid": user_id,
                            "cid": cat_id,
                            "amt": amt,
                            "tx_type": tx_type,
                            "descr": desc,
                            "tx_date": tx_date,
                            "src_id": src_id,
                            "pm": pm,
                        },
                    )
                    if src_id:
                        existing_src_ids.add(src_id)
                    existing_sigs.add(sig)
                    inserted += 1

                cur.execute("SELECT COUNT(*) FROM TRANSACTIONS WHERE USER_ID = :uid", {"uid": user_id})
                total_after = int(cur.fetchone()[0])
            conn.commit()
            return {"inserted": inserted, "skipped_duplicates": skipped, "total_after": total_after}
        except Exception:
            conn.rollback()
            raise


def fetch_budgets_oracle(
    user_id: int = 1,
    oracle_config: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Load monthly and category budgets from Oracle into canonical budgets dict."""
    monthly: Dict[str, float] = {}
    category_map: Dict[str, Dict[str, float]] = {}

    with get_oracle_connection(oracle_config) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT TO_CHAR(BUDGET_MONTH, 'YYYY-MM'), TOTAL_BUDGET FROM MONTHLY_BUDGETS WHERE USER_ID = :uid ORDER BY BUDGET_MONTH",
                {"uid": user_id},
            )
            for ym, amt in cur.fetchall():
                monthly[str(ym)] = round(float(amt), 2)

            cur.execute(
                """
                SELECT TO_CHAR(cb.BUDGET_MONTH, 'YYYY-MM'), c.CATEGORY_NAME, cb.CATEGORY_BUDGET
                FROM CATEGORY_BUDGETS cb
                JOIN CATEGORIES c ON cb.CATEGORY_ID = c.CATEGORY_ID
                WHERE cb.USER_ID = :uid
                ORDER BY cb.BUDGET_MONTH, c.CATEGORY_NAME
                """,
                {"uid": user_id},
            )
            for ym, cname, amt in cur.fetchall():
                category_map.setdefault(str(ym), {})[str(cname)] = round(float(amt), 2)

    return {"monthly_budgets": monthly, "category_budgets": category_map}


def upsert_monthly_budget_oracle(
    year_month: str,
    total_budget: float,
    user_id: int = 1,
    oracle_config: Optional[Dict[str, str]] = None,
) -> None:
    """Create or update a monthly budget in Oracle MONTHLY_BUDGETS."""
    amt = round(float(total_budget), 2)
    if amt <= 0:
        raise ValueError("Oracle MONTHLY_BUDGETS requires total_budget > 0.")

    with get_oracle_connection(oracle_config) as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    MERGE INTO MONTHLY_BUDGETS mb
                    USING (SELECT :uid AS USER_ID, TO_DATE(:ym || '-01', 'YYYY-MM-DD') AS BUDGET_MONTH, :amt AS TOTAL_BUDGET FROM DUAL) src
                    ON (mb.USER_ID = src.USER_ID AND TRUNC(mb.BUDGET_MONTH, 'MM') = TRUNC(src.BUDGET_MONTH, 'MM'))
                    WHEN MATCHED THEN UPDATE SET mb.TOTAL_BUDGET = src.TOTAL_BUDGET
                    WHEN NOT MATCHED THEN INSERT (USER_ID, BUDGET_MONTH, TOTAL_BUDGET) VALUES (src.USER_ID, src.BUDGET_MONTH, src.TOTAL_BUDGET)
                    """,
                    {"uid": user_id, "ym": year_month, "amt": amt},
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def upsert_category_budgets_oracle(
    year_month: str,
    category_budgets: Dict[str, float],
    user_id: int = 1,
    oracle_config: Optional[Dict[str, str]] = None,
) -> None:
    """Create or update category budgets in Oracle CATEGORY_BUDGETS."""
    with get_oracle_connection(oracle_config) as conn:
        try:
            with conn.cursor() as cur:
                for cname, amt in category_budgets.items():
                    val = round(float(amt), 2)
                    if val <= 0:
                        continue
                    cat_id = _resolve_category_id_oracle(cur, user_id, cname, "EXPENSE")
                    cur.execute(
                        """
                        MERGE INTO CATEGORY_BUDGETS cb
                        USING (SELECT :uid AS USER_ID, :cid AS CATEGORY_ID, TO_DATE(:ym || '-01', 'YYYY-MM-DD') AS BUDGET_MONTH, :amt AS CATEGORY_BUDGET FROM DUAL) src
                        ON (cb.USER_ID = src.USER_ID AND cb.CATEGORY_ID = src.CATEGORY_ID AND TRUNC(cb.BUDGET_MONTH, 'MM') = TRUNC(src.BUDGET_MONTH, 'MM'))
                        WHEN MATCHED THEN UPDATE SET cb.CATEGORY_BUDGET = src.CATEGORY_BUDGET
                        WHEN NOT MATCHED THEN INSERT (USER_ID, CATEGORY_ID, BUDGET_MONTH, CATEGORY_BUDGET) VALUES (src.USER_ID, src.CATEGORY_ID, src.BUDGET_MONTH, src.CATEGORY_BUDGET)
                        """,
                        {"uid": user_id, "cid": cat_id, "ym": year_month, "amt": val},
                    )
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def fetch_budget_alerts_oracle(
    user_id: int = 1,
    oracle_config: Optional[Dict[str, str]] = None,
) -> pd.DataFrame:
    """Fetch triggered budget alerts from FINTRACK.BUDGET_ALERTS."""
    with get_oracle_connection(oracle_config) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT ALERT_ID, ALERT_TYPE, ALERT_MESSAGE, TO_CHAR(ALERT_DATE, 'YYYY-MM-DD HH24:MI:SS')
                FROM BUDGET_ALERTS
                WHERE USER_ID = :uid
                ORDER BY ALERT_ID DESC
                """,
                {"uid": user_id},
            )
            rows = cur.fetchall()
    return pd.DataFrame(rows, columns=["alert_id", "alert_type", "alert_message", "alert_date"])


def call_budget_check_procedure(
    df: pd.DataFrame,
    year_month: str,
    allocated_budget: float,
    user_id: int = 1,
    oracle_config: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Invoke Oracle PL/SQL SP_GET_MONTHLY_BUDGET_STATUS when connected, else local equivalent."""
    if is_oracle_configured(oracle_config):
        try:
            with get_oracle_connection(oracle_config) as conn:
                with conn.cursor() as cur:
                    out_gross = cur.var(oracledb.NUMBER)
                    out_refunds = cur.var(oracledb.NUMBER)
                    out_net = cur.var(oracledb.NUMBER)
                    out_budget = cur.var(oracledb.NUMBER)
                    out_remaining = cur.var(oracledb.NUMBER)
                    out_util = cur.var(oracledb.NUMBER)
                    out_status = cur.var(oracledb.STRING)
                    out_msg = cur.var(oracledb.STRING)

                    budget_dt = datetime.strptime(f"{year_month}-01", "%Y-%m-%d").date()
                    cur.callproc(
                        "SP_GET_MONTHLY_BUDGET_STATUS",
                        [
                            user_id,
                            budget_dt,
                            out_gross,
                            out_refunds,
                            out_net,
                            out_budget,
                            out_remaining,
                            out_util,
                            out_status,
                            out_msg,
                        ],
                    )
                    return {
                        "source": "ORACLE_PLSQL",
                        "gross_expenses": float(out_gross.getvalue() or 0.0),
                        "total_refunds": float(out_refunds.getvalue() or 0.0),
                        "net_expenses": float(out_net.getvalue() or 0.0),
                        "allocated_budget": float(out_budget.getvalue() or 0.0),
                        "remaining_budget": float(out_remaining.getvalue() or 0.0),
                        "utilisation_pct": float(out_util.getvalue() or 0.0),
                        "status": str(out_status.getvalue()),
                        "message": str(out_msg.getvalue()),
                    }
        except Exception:
            pass

    month_df = df[df["year_month"] == year_month] if not df.empty else df
    gross_exp = round(float(month_df[month_df["transaction_type"] == "EXPENSE"]["amount"].sum()), 2) if not month_df.empty else 0.0
    total_ref = round(float(month_df[month_df["transaction_type"] == "REFUND"]["amount"].sum()), 2) if not month_df.empty else 0.0
    net_exp = round(float(month_df["net_expense_impact"].sum()), 2) if not month_df.empty else 0.0
    status, remaining, util, msg = evaluate_budget_status(net_exp, allocated_budget)
    return {
        "source": "PYTHON_PARITY_ENGINE",
        "gross_expenses": gross_exp,
        "total_refunds": total_ref,
        "net_expenses": net_exp,
        "allocated_budget": round(float(allocated_budget), 2),
        "remaining_budget": remaining,
        "utilisation_pct": util,
        "status": status,
        "message": msg,
    }
