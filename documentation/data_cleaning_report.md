# Data Cleaning & Reconciliation Report

## 1. Pipeline Overview (`python/data_cleaning.py`)
The cleaning pipeline processes raw CSV exports without silently dropping records: every excluded row is logged in `excluded_df` with an explicit `exclusion_reason`, and a `ReconciliationReport` verifies row-count and monetary balance invariants.

### Transformations Applied
1. **Empty CSV Handling:** Zero-byte or header-only CSV files return an empty schema-compliant DataFrame with `is_empty_source = True`.
2. **Date Standardisation (`parse_standard_date`):** Converts `YYYY-MM-DD`, `DD/MM/YYYY`, `DD-MM-YYYY`, and month-end boundary dates into ISO `YYYY-MM-DD`. Unparseable dates (`32/13/2026`) are excluded as `INVALID_OR_MISSING_DATE`.
3. **Amount Validation (`parse_valid_amount`):** Strips currency symbols/commas and rejects non-numeric, zero, or negative amounts (`-250.00`, `INVALID_AMT`) as `INVALID_OR_NON_POSITIVE_AMOUNT`.
4. **Missing Description Handling:** Blank/null descriptions are preserved (never dropped if date & amount are valid), normalised to `"Missing Description"`, flagged `is_missing_description = True`, and categorised as `Uncategorised`.
5. **Deduplication:** Composite signature `(user_id, transaction_date, normalized_description_lower, transaction_type, payment_method, amount)` removes duplicate exports, retaining the first occurrence and logging duplicates as `DUPLICATE_TRANSACTION`.
6. **Refund & Income Separation:** Computes `net_expense_impact` (`+amount` for `EXPENSE`, `-amount` for `REFUND`, `0.0` for `INCOME`).

## 2. Source-to-Cleaned Reconciliation (`data/sample_expenses.csv`)

| Metric | Value | Notes |
|---|---|---|
| Raw CSV Rows | `69` | Input source (`sample_expenses.csv`) |
| Excluded — Invalid Dates | `1` | `32/13/2026` |
| Excluded — Invalid Amounts | `2` | `-250.00`, `INVALID_AMT` |
| Excluded — Duplicates | `2` | `Zomato Lunch` (₹420), `Uber Commute` (₹580) |
| **Cleaned Output Rows** | **`64`** | `64 + 1 + 2 + 2 = 69` (`reconciled_row_count_ok = True`) |
| Raw Valid Gross Expenses | `₹77,348.00` | Before deduplication |
| Raw Valid Refunds | `₹1,499.00` | `Swiggy ₹150` + `Flipkart ₹999` + `IRCTC ₹350` |
| Excluded Duplicate Net Expense | `₹1,000.00` | `₹420.00 + ₹580.00` |
| **Cleaned Net Expenses** | **`₹74,849.00`** | `77,348 - 1,499 - 1,000 = 74,849` (`reconciled_net_expense_ok = True`) |
| **Cleaned Total Income** | **`₹85,500.00`** | `reconciled_income_ok = True` |
