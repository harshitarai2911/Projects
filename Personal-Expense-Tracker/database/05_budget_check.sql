-- ============================================================================
-- File: 05_budget_check.sql
-- Project: FINTRACK - Personal Finance Management System
-- Description: Refund-aware PL/SQL procedures and trigger for monthly and
--              category budget monitoring and automated alerts.
-- ============================================================================

-- 1. Structured Budget Validation Procedure (callable from Python oracledb)
CREATE OR REPLACE PROCEDURE SP_GET_MONTHLY_BUDGET_STATUS (
    p_user_id          IN  NUMBER,
    p_budget_month     IN  DATE,
    p_gross_expenses   OUT NUMBER,
    p_total_refunds    OUT NUMBER,
    p_net_expenses     OUT NUMBER,
    p_total_budget     OUT NUMBER,
    p_remaining_budget OUT NUMBER,
    p_used_percent     OUT NUMBER,
    p_status           OUT VARCHAR2,
    p_message          OUT VARCHAR2
) IS
BEGIN
    BEGIN
        SELECT TOTAL_BUDGET
        INTO p_total_budget
        FROM MONTHLY_BUDGETS
        WHERE USER_ID = p_user_id
          AND TRUNC(BUDGET_MONTH, 'MM') = TRUNC(p_budget_month, 'MM');
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            p_total_budget := 0;
    END;

    SELECT
        NVL(SUM(CASE WHEN TRANSACTION_TYPE = 'EXPENSE' THEN AMOUNT ELSE 0 END), 0),
        NVL(SUM(CASE WHEN TRANSACTION_TYPE = 'REFUND'  THEN AMOUNT ELSE 0 END), 0),
        NVL(SUM(CASE
            WHEN TRANSACTION_TYPE = 'EXPENSE' THEN AMOUNT
            WHEN TRANSACTION_TYPE = 'REFUND'  THEN -AMOUNT
            ELSE 0
        END), 0)
    INTO p_gross_expenses, p_total_refunds, p_net_expenses
    FROM TRANSACTIONS
    WHERE USER_ID = p_user_id
      AND TRUNC(TRANSACTION_DATE, 'MM') = TRUNC(p_budget_month, 'MM');

    p_gross_expenses := ROUND(p_gross_expenses, 2);
    p_total_refunds  := ROUND(p_total_refunds, 2);
    p_net_expenses   := ROUND(p_net_expenses, 2);
    p_total_budget   := ROUND(p_total_budget, 2);

    IF p_total_budget <= 0 THEN
        p_remaining_budget := 0;
        p_used_percent     := 0;
        p_status           := 'NO_BUDGET_SET';
        p_message          := 'No monthly budget allocated for ' || TO_CHAR(p_budget_month, 'YYYY-MM') || '.';
    ELSE
        p_remaining_budget := ROUND(p_total_budget - p_net_expenses, 2);
        p_used_percent     := ROUND((p_net_expenses / p_total_budget) * 100, 2);

        IF p_net_expenses > p_total_budget THEN
            p_status  := 'EXCEEDED';
            p_message := 'Budget breached by ' || TO_CHAR(ROUND(p_net_expenses - p_total_budget, 2), 'FM999,999,990.00')
                         || ' (' || TO_CHAR(p_used_percent, 'FM990.00') || '% utilised).';
        ELSIF ABS(p_net_expenses - p_total_budget) < 0.01 THEN
            p_remaining_budget := 0;
            p_used_percent     := 100;
            p_status           := 'AT_BUDGET';
            p_message          := 'Monthly expenses are exactly equal to the allocated budget (100.0%).';
        ELSIF p_used_percent >= 85 THEN
            p_status  := 'WITHIN_BUDGET';
            p_message := 'Approaching budget limit: ' || TO_CHAR(p_used_percent, 'FM990.00')
                         || '% utilised, ' || TO_CHAR(p_remaining_budget, 'FM999,999,990.00') || ' remaining.';
        ELSE
            p_status  := 'WITHIN_BUDGET';
            p_message := 'Budget on track: ' || TO_CHAR(p_used_percent, 'FM990.00')
                         || '% utilised, ' || TO_CHAR(p_remaining_budget, 'FM999,999,990.00') || ' remaining.';
        END IF;
    END IF;
END SP_GET_MONTHLY_BUDGET_STATUS;
/

-- 2. Interactive SQL*Plus Wrapper Procedure
CREATE OR REPLACE PROCEDURE SP_CHECK_MONTHLY_BUDGET (
    p_user_id      IN NUMBER,
    p_budget_month IN DATE
) IS
    v_gross     NUMBER(12, 2);
    v_refunds   NUMBER(12, 2);
    v_net       NUMBER(12, 2);
    v_budget    NUMBER(12, 2);
    v_remaining NUMBER(12, 2);
    v_pct       NUMBER(7, 2);
    v_status    VARCHAR2(30);
    v_msg       VARCHAR2(400);
BEGIN
    SP_GET_MONTHLY_BUDGET_STATUS(
        p_user_id, p_budget_month, v_gross, v_refunds, v_net, v_budget, v_remaining, v_pct, v_status, v_msg
    );
    DBMS_OUTPUT.PUT_LINE('Monthly Budget: ' || v_budget);
    DBMS_OUTPUT.PUT_LINE('Gross Expenses: ' || v_gross);
    DBMS_OUTPUT.PUT_LINE('Total Refunds: ' || v_refunds);
    DBMS_OUTPUT.PUT_LINE('Net Expenses: ' || v_net);
    DBMS_OUTPUT.PUT_LINE('Remaining Budget: ' || v_remaining);
    DBMS_OUTPUT.PUT_LINE('Status: ' || REPLACE(v_status, '_', ' '));
    DBMS_OUTPUT.PUT_LINE('Details: ' || v_msg);
END SP_CHECK_MONTHLY_BUDGET;
/

-- 3. Category-Level Budget Check Procedure
CREATE OR REPLACE PROCEDURE SP_CHECK_CATEGORY_BUDGETS (
    p_user_id      IN NUMBER,
    p_budget_month IN DATE
) IS
BEGIN
    FOR rec IN (
        SELECT c.CATEGORY_NAME,
               cb.CATEGORY_BUDGET,
               NVL(SUM(CASE
                   WHEN t.TRANSACTION_TYPE = 'EXPENSE' THEN t.AMOUNT
                   WHEN t.TRANSACTION_TYPE = 'REFUND'  THEN -t.AMOUNT
                   ELSE 0
               END), 0) AS NET_EXPENSES
        FROM CATEGORY_BUDGETS cb
        JOIN CATEGORIES c ON cb.CATEGORY_ID = c.CATEGORY_ID
        LEFT JOIN TRANSACTIONS t
          ON cb.USER_ID = t.USER_ID
         AND cb.CATEGORY_ID = t.CATEGORY_ID
         AND TRUNC(cb.BUDGET_MONTH, 'MM') = TRUNC(t.TRANSACTION_DATE, 'MM')
         AND t.TRANSACTION_TYPE IN ('EXPENSE', 'REFUND')
        WHERE cb.USER_ID = p_user_id
          AND TRUNC(cb.BUDGET_MONTH, 'MM') = TRUNC(p_budget_month, 'MM')
        GROUP BY c.CATEGORY_NAME, cb.CATEGORY_BUDGET
    ) LOOP
        DBMS_OUTPUT.PUT_LINE('Category: ' || rec.CATEGORY_NAME);
        DBMS_OUTPUT.PUT_LINE('Budget: ' || rec.CATEGORY_BUDGET);
        DBMS_OUTPUT.PUT_LINE('Net Expenses: ' || rec.NET_EXPENSES);
        DBMS_OUTPUT.PUT_LINE('Remaining: ' || (rec.CATEGORY_BUDGET - rec.NET_EXPENSES));
        IF rec.NET_EXPENSES > rec.CATEGORY_BUDGET THEN
            DBMS_OUTPUT.PUT_LINE('Status: EXCEEDED');
        ELSIF ABS(rec.NET_EXPENSES - rec.CATEGORY_BUDGET) < 0.01 THEN
            DBMS_OUTPUT.PUT_LINE('Status: AT BUDGET');
        ELSE
            DBMS_OUTPUT.PUT_LINE('Status: WITHIN BUDGET');
        END IF;
        DBMS_OUTPUT.PUT_LINE('----------------------');
    END LOOP;
END SP_CHECK_CATEGORY_BUDGETS;
/

-- 4. Statement-Level Refund-Aware Budget Alert Trigger
CREATE OR REPLACE TRIGGER TRG_BUDGET_ALERT
AFTER INSERT OR UPDATE ON TRANSACTIONS
BEGIN
    INSERT INTO BUDGET_ALERTS (USER_ID, BUDGET_ID, ALERT_MESSAGE, ALERT_TYPE)
    SELECT mb.USER_ID, mb.BUDGET_ID,
           'Monthly budget exceeded for ' || TO_CHAR(mb.BUDGET_MONTH, 'YYYY-MM'),
           'EXCEEDED'
    FROM MONTHLY_BUDGETS mb
    WHERE (
        SELECT NVL(SUM(CASE WHEN t.TRANSACTION_TYPE = 'EXPENSE' THEN t.AMOUNT WHEN t.TRANSACTION_TYPE = 'REFUND' THEN -t.AMOUNT ELSE 0 END), 0)
        FROM TRANSACTIONS t
        WHERE t.USER_ID = mb.USER_ID
          AND TRUNC(t.TRANSACTION_DATE, 'MM') = TRUNC(mb.BUDGET_MONTH, 'MM')
    ) > mb.TOTAL_BUDGET
    AND NOT EXISTS (
        SELECT 1 FROM BUDGET_ALERTS ba
        WHERE ba.USER_ID = mb.USER_ID
          AND ba.BUDGET_ID = mb.BUDGET_ID
          AND ba.ALERT_TYPE = 'EXCEEDED'
    );

    INSERT INTO BUDGET_ALERTS (USER_ID, BUDGET_ID, ALERT_MESSAGE, ALERT_TYPE)
    SELECT mb.USER_ID, mb.BUDGET_ID,
           'Monthly budget approaching/at limit for ' || TO_CHAR(mb.BUDGET_MONTH, 'YYYY-MM'),
           'APPROACHING'
    FROM MONTHLY_BUDGETS mb
    WHERE (
        SELECT NVL(SUM(CASE WHEN t.TRANSACTION_TYPE = 'EXPENSE' THEN t.AMOUNT WHEN t.TRANSACTION_TYPE = 'REFUND' THEN -t.AMOUNT ELSE 0 END), 0)
        FROM TRANSACTIONS t
        WHERE t.USER_ID = mb.USER_ID
          AND TRUNC(t.TRANSACTION_DATE, 'MM') = TRUNC(mb.BUDGET_MONTH, 'MM')
    ) BETWEEN (mb.TOTAL_BUDGET * 0.85) AND mb.TOTAL_BUDGET
    AND NOT EXISTS (
        SELECT 1 FROM BUDGET_ALERTS ba
        WHERE ba.USER_ID = mb.USER_ID
          AND ba.BUDGET_ID = mb.BUDGET_ID
          AND ba.ALERT_TYPE IN ('APPROACHING', 'EXCEEDED')
    );

    INSERT INTO BUDGET_ALERTS (USER_ID, CATEGORY_BUDGET_ID, ALERT_MESSAGE, ALERT_TYPE)
    SELECT cb.USER_ID, cb.CATEGORY_BUDGET_ID,
           'Category budget exceeded for ' || TO_CHAR(cb.BUDGET_MONTH, 'YYYY-MM') || ': ' || c.CATEGORY_NAME,
           'EXCEEDED'
    FROM CATEGORY_BUDGETS cb
    JOIN CATEGORIES c ON c.CATEGORY_ID = cb.CATEGORY_ID
    WHERE (
        SELECT NVL(SUM(CASE WHEN t.TRANSACTION_TYPE = 'EXPENSE' THEN t.AMOUNT WHEN t.TRANSACTION_TYPE = 'REFUND' THEN -t.AMOUNT ELSE 0 END), 0)
        FROM TRANSACTIONS t
        WHERE t.USER_ID = cb.USER_ID
          AND t.CATEGORY_ID = cb.CATEGORY_ID
          AND TRUNC(t.TRANSACTION_DATE, 'MM') = TRUNC(cb.BUDGET_MONTH, 'MM')
    ) > cb.CATEGORY_BUDGET
    AND NOT EXISTS (
        SELECT 1 FROM BUDGET_ALERTS ba
        WHERE ba.USER_ID = cb.USER_ID
          AND ba.CATEGORY_BUDGET_ID = cb.CATEGORY_BUDGET_ID
          AND ba.ALERT_TYPE = 'EXCEEDED'
    );
END TRG_BUDGET_ALERT;
/
