# Database Schema Documentation (`FINTRACK` Schema)

Target PDB: `FREEPDB1` inside container `oracle-free` (Oracle Database 26ai Free).

## 1. Tables Summary

| Table | Primary Key | Purpose | Current Live Row Count |
|---|---|---|---|
| `APP_USERS` | `USER_ID` (Identity `NUMBER`) | Registered user accounts & credentials | 1 (`USER_ID = 1`) |
| `CATEGORIES` | `CATEGORY_ID` (Identity `NUMBER`) | Per-user `INCOME` and `EXPENSE` categories | 13 |
| `TRANSACTIONS` | `TRANSACTION_ID` (Identity `NUMBER`) | Financial ledger (`INCOME`, `EXPENSE`, `REFUND`) with `SOURCE_TXN_ID` & `PAYMENT_METHOD` | 68 (4 original + 64 imported) |
| `MONTHLY_BUDGETS` | `BUDGET_ID` (Identity `NUMBER`) | Monthly spending cap (`BUDGET_MONTH` stored as 1st of month `DATE`) | 4 (`2026-01`, `02`, `03`, `12`) |
| `CATEGORY_BUDGETS` | `CATEGORY_BUDGET_ID` (Identity `NUMBER`) | Category spending cap per month | 33 (`2026-01`–`03` + `12`) |
| `BUDGET_ALERTS` | `ALERT_ID` (Identity `NUMBER`) | Trigger-populated `APPROACHING`, `AT_BUDGET`, `EXCEEDED` alerts | 1+ |

## 2. Refund Accounting Design
- `TRANSACTIONS.TRANSACTION_TYPE` enforces `CHECK (TRANSACTION_TYPE IN ('INCOME', 'EXPENSE', 'REFUND'))`.
- `AMOUNT` is always stored strictly positive (`CHECK (AMOUNT > 0)`).
- Refunds remain distinct from `INCOME` and reduce net expenditure in all views, PL/SQL procedures, and triggers:
  - `NET_EXPENSES = SUM(CASE WHEN TRANSACTION_TYPE = 'EXPENSE' THEN AMOUNT WHEN TRANSACTION_TYPE = 'REFUND' THEN -AMOUNT ELSE 0 END)`
  - `NET_BALANCE = TOTAL_INCOME - NET_EXPENSES`

## 3. Import Deduplication Design
- `SOURCE_TXN_ID VARCHAR2(30)` retains CSV identifiers (`TXN-0001`..`TXN-0064`) without conflicting with the numeric Identity `TRANSACTION_ID` primary key.
- Function-based unique index `UQ_TX_USER_SOURCE` on `(CASE WHEN SOURCE_TXN_ID IS NOT NULL THEN USER_ID END, SOURCE_TXN_ID)` guarantees re-importing the same CSV ID is rejected cleanly while allowing `NULL` `SOURCE_TXN_ID` for manual UI entries.
