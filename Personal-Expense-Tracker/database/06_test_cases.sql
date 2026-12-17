-- ============================================================================
-- File: 06_test_cases.sql
-- Project: FINTRACK - Personal Finance Management System
-- Description: Non-destructive Oracle SQL & PL/SQL verification suite testing
--              constraints, FK integrity, duplicate prevention, refunds, views,
--              stored procedures, and trigger alerts (with ROLLBACK safety).
-- ============================================================================

SET SERVEROUTPUT ON;
SET LINESIZE 200;

-- Test 1: PL/SQL SP_GET_MONTHLY_BUDGET_STATUS across WITHIN / AT / EXCEEDED / NO_BUDGET
DECLARE
    v_gross   NUMBER;
    v_refunds NUMBER;
    v_net     NUMBER;
    v_budget  NUMBER;
    v_rem     NUMBER;
    v_pct     NUMBER;
    v_status  VARCHAR2(30);
    v_msg     VARCHAR2(400);

    PROCEDURE check_month(p_dt DATE, p_expected VARCHAR2) IS
    BEGIN
        FINTRACK.SP_GET_MONTHLY_BUDGET_STATUS(1, p_dt, v_gross, v_refunds, v_net, v_budget, v_rem, v_pct, v_status, v_msg);
        DBMS_OUTPUT.PUT_LINE(
            'Month=' || TO_CHAR(p_dt, 'YYYY-MM') ||
            ' | Net=' || v_net || ' | Budget=' || v_budget ||
            ' | Status=' || v_status || ' | Expected=' || p_expected ||
            ' | ' || CASE WHEN v_status = p_expected THEN 'PASS' ELSE 'FAIL' END
        );
    END;
BEGIN
    DBMS_OUTPUT.PUT_LINE('=== TEST 1: MONTHLY BUDGET BOUNDARIES ===');
    check_month(DATE '2026-01-01', 'WITHIN_BUDGET');
    check_month(DATE '2026-02-01', 'AT_BUDGET');
    check_month(DATE '2026-03-01', 'EXCEEDED');
    check_month(DATE '2026-12-01', 'WITHIN_BUDGET');
    check_month(DATE '2026-04-01', 'NO_BUDGET_SET');

    DBMS_OUTPUT.PUT_LINE('=== TEST 1B: CATEGORY BUDGETS PROCEDURE ===');
    FINTRACK.SP_CHECK_CATEGORY_BUDGETS(1, DATE '2026-03-01');
END;
/

-- Test 2: CHECK & FK Constraints (invalid amount, invalid type, invalid FK, duplicate SOURCE_TXN_ID)
DECLARE
    v_cat_id NUMBER;
    PROCEDURE assert_fails(p_label VARCHAR2, p_sql VARCHAR2) IS
    BEGIN
        SAVEPOINT sp_test;
        EXECUTE IMMEDIATE p_sql;
        ROLLBACK TO sp_test;
        DBMS_OUTPUT.PUT_LINE(p_label || ': FAIL (unexpectedly succeeded)');
    EXCEPTION
        WHEN OTHERS THEN
            ROLLBACK TO sp_test;
            DBMS_OUTPUT.PUT_LINE(p_label || ': PASS (blocked: SQLCODE ' || SQLCODE || ')');
    END;
BEGIN
    SELECT CATEGORY_ID INTO v_cat_id FROM FINTRACK.CATEGORIES WHERE USER_ID = 1 AND CATEGORY_NAME = 'Food';
    DBMS_OUTPUT.PUT_LINE('=== TEST 2: CONSTRAINT ENFORCEMENT ===');
    assert_fails('Non-positive amount (-100)',
        'INSERT INTO FINTRACK.TRANSACTIONS (USER_ID, CATEGORY_ID, AMOUNT, TRANSACTION_TYPE, DESCRIPTION, TRANSACTION_DATE) VALUES (1, ' || v_cat_id || ', -100, ''EXPENSE'', ''Test'', DATE ''2026-03-15'')');
    assert_fails('Zero amount (0)',
        'INSERT INTO FINTRACK.TRANSACTIONS (USER_ID, CATEGORY_ID, AMOUNT, TRANSACTION_TYPE, DESCRIPTION, TRANSACTION_DATE) VALUES (1, ' || v_cat_id || ', 0, ''EXPENSE'', ''Test'', DATE ''2026-03-15'')');
    assert_fails('Invalid transaction type (TRANSFER)',
        'INSERT INTO FINTRACK.TRANSACTIONS (USER_ID, CATEGORY_ID, AMOUNT, TRANSACTION_TYPE, DESCRIPTION, TRANSACTION_DATE) VALUES (1, ' || v_cat_id || ', 100, ''TRANSFER'', ''Test'', DATE ''2026-03-15'')');
    assert_fails('Invalid FK user_id (9999)',
        'INSERT INTO FINTRACK.TRANSACTIONS (USER_ID, CATEGORY_ID, AMOUNT, TRANSACTION_TYPE, DESCRIPTION, TRANSACTION_DATE) VALUES (9999, ' || v_cat_id || ', 100, ''EXPENSE'', ''Test'', DATE ''2026-03-15'')');
    assert_fails('Invalid FK category_id (9999)',
        'INSERT INTO FINTRACK.TRANSACTIONS (USER_ID, CATEGORY_ID, AMOUNT, TRANSACTION_TYPE, DESCRIPTION, TRANSACTION_DATE) VALUES (1, 9999, 100, ''EXPENSE'', ''Test'', DATE ''2026-03-15'')');
    assert_fails('Duplicate SOURCE_TXN_ID (TXN-0001)',
        'INSERT INTO FINTRACK.TRANSACTIONS (USER_ID, CATEGORY_ID, AMOUNT, TRANSACTION_TYPE, DESCRIPTION, TRANSACTION_DATE, SOURCE_TXN_ID) VALUES (1, ' || v_cat_id || ', 100, ''EXPENSE'', ''Dup'', DATE ''2026-03-15'', ''TXN-0001'')');
END;
/

-- Test 3: Trigger Rollback Test (Verify TRG_BUDGET_ALERT fires on insert and rolls back cleanly)
DECLARE
    v_cat_id NUMBER;
    v_alerts_before NUMBER;
    v_alerts_after  NUMBER;
BEGIN
    SAVEPOINT sp_trig;
    SELECT CATEGORY_ID INTO v_cat_id FROM FINTRACK.CATEGORIES WHERE USER_ID = 1 AND CATEGORY_NAME = 'Food';
    SELECT COUNT(*) INTO v_alerts_before FROM FINTRACK.BUDGET_ALERTS;

    -- Insert large Dec expense so 2026-12 exceeds 15000 budget inside savepoint
    INSERT INTO FINTRACK.TRANSACTIONS (USER_ID, CATEGORY_ID, AMOUNT, TRANSACTION_TYPE, DESCRIPTION, TRANSACTION_DATE, PAYMENT_METHOD)
    VALUES (1, v_cat_id, 13000, 'EXPENSE', 'Trigger Test Expense', DATE '2026-12-12', 'UPI');

    SELECT COUNT(*) INTO v_alerts_after FROM FINTRACK.BUDGET_ALERTS;
    DBMS_OUTPUT.PUT_LINE('=== TEST 3: TRIGGER ALERT TEST ===');
    DBMS_OUTPUT.PUT_LINE('Alerts before=' || v_alerts_before || ', after=' || v_alerts_after ||
                         ' -> ' || CASE WHEN v_alerts_after > v_alerts_before THEN 'PASS' ELSE 'FAIL' END);
    ROLLBACK TO sp_trig;
END;
/

-- Test 4: View Reconciliation Check
SELECT
    YEAR_MONTH,
    GROSS_EXPENSES,
    TOTAL_REFUNDS,
    TOTAL_EXPENSES AS NET_EXPENSES,
    CASE WHEN TOTAL_EXPENSES = (GROSS_EXPENSES - TOTAL_REFUNDS) THEN 'PASS' ELSE 'FAIL' END AS REFUND_MATH_CHECK
FROM FINTRACK.VW_MONTHLY_EXPENSE_SUMMARY
WHERE USER_ID = 1
ORDER BY YEAR_MONTH;
