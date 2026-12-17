"""Automatic rule-based expense categorisation engine.

Classifies transaction descriptions into predefined financial categories using
case-insensitive keyword matching, while preserving explicit manual overrides
and handling Income, Refund, and Uncategorised entries consistently.
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Tuple

VALID_CATEGORIES: Tuple[str, ...] = (
    "Food",
    "Travel",
    "Shopping",
    "Education",
    "Healthcare",
    "Entertainment",
    "Bills",
    "Rent",
    "Groceries",
    "Others",
    "Uncategorised",
)

EXPENSE_CATEGORIES: Tuple[str, ...] = (
    "Food",
    "Travel",
    "Shopping",
    "Education",
    "Healthcare",
    "Entertainment",
    "Bills",
    "Rent",
    "Groceries",
    "Others",
    "Uncategorised",
)

INCOME_CATEGORY = "Income"

PAYMENT_METHODS: Tuple[str, ...] = (
    "UPI",
    "Debit Card",
    "Credit Card",
    "Net Banking",
    "Cash",
    "Wallet",
)

TRANSACTION_TYPES: Tuple[str, ...] = ("EXPENSE", "INCOME", "REFUND")

# Ordered keyword rules: more specific multi-word or domain keywords appear first
DEFAULT_KEYWORD_RULES: Dict[str, List[str]] = {
    "Food": [
        "swiggy",
        "zomato",
        "restaurant",
        "cafe",
        "coffee",
        "starbucks",
        "domino",
        "pizza",
        "burger",
        "mcdonald",
        "kfc",
        "biryani",
        "canteen",
        "mess",
        "bakery",
        "dining",
        "lunch",
        "dinner",
        "breakfast",
        "tea stall",
        "food court",
    ],
    "Groceries": [
        "bigbasket",
        "blinkit",
        "zepto",
        "instamart",
        "dmart",
        "reliance fresh",
        "supermarket",
        "grocery",
        "groceries",
        "vegetables",
        "fruits",
        "milk",
        "dairy",
        "kirana",
        "provision",
    ],
    "Travel": [
        "uber",
        "ola",
        "rapido",
        "metro",
        "bus",
        "irctc",
        "train",
        "flight",
        "indigo",
        "fuel",
        "petrol",
        "diesel",
        "parking",
        "toll",
        "auto",
        "cab",
        "rickshaw",
        "commute",
        "travel",
    ],
    "Shopping": [
        "amazon",
        "flipkart",
        "myntra",
        "ajio",
        "meesho",
        "nykaa",
        "decathlon",
        "mall",
        "apparel",
        "shoes",
        "clothing",
        "electronics",
        "shopping",
        "retail",
    ],
    "Education": [
        "college",
        "university",
        "tuition",
        "semester",
        "exam fee",
        "books",
        "book",
        "stationery",
        "courses",
        "course",
        "udemy",
        "coursera",
        "nptel",
        "workshop",
        "certification",
        "lab manual",
        "library",
    ],
    "Healthcare": [
        "hospital",
        "clinic",
        "doctor",
        "pharmacy",
        "apollo",
        "medplus",
        "1mg",
        "pharmeasy",
        "medicine",
        "medical",
        "dental",
        "diagnostic",
        "lab test",
        "health",
        "checkup",
    ],
    "Entertainment": [
        "netflix",
        "spotify",
        "prime video",
        "hotstar",
        "bookmyshow",
        "movie",
        "cinema",
        "pvr",
        "inox",
        "concert",
        "gaming",
        "steam",
        "playstation",
        "amusement",
        "youtube premium",
    ],
    "Bills": [
        "electricity",
        "water",
        "recharge",
        "jio",
        "airtel",
        "vi ",
        "broadband",
        "wifi",
        "internet",
        "gas bill",
        "lpg",
        "cylinder",
        "dth",
        "utility",
        "postpaid",
        "prepaid",
        "mobile bill",
    ],
    "Rent": [
        "rent",
        "landlord",
        "hostel",
        "pg accommodation",
        "pg rent",
        "flat rent",
        "house rent",
        "lease",
        "maintenance charge",
        "society fee",
    ],
    "Others": [
        "gift",
        "donation",
        "charity",
        "temple",
        "laundry",
        "salon",
        "haircut",
        "courier",
        "postage",
        "atm fee",
        "bank charge",
        "miscellaneous",
    ],
}


def normalize_description(description: Optional[str]) -> str:
    """Return a clean, single-spaced description string."""
    if description is None:
        return ""
    text = str(description).strip()
    if text.lower() in {"nan", "none", "null", "na", "n/a", ""}:
        return ""
    return re.sub(r"\s+", " ", text)


def _keyword_matches(text_lower: str, keyword: str) -> bool:
    """Match keyword using word boundaries for short tokens and substring for phrases."""
    kw = keyword.strip().lower()
    if not kw:
        return False
    if len(kw) <= 3 and kw.isalpha():
        return bool(re.search(rf"\b{re.escape(kw)}\b", text_lower))
    return kw in text_lower


def categorise_transaction(
    description: Optional[str],
    transaction_type: str = "EXPENSE",
    existing_category: Optional[str] = None,
    custom_rules: Optional[Dict[str, Iterable[str]]] = None,
    force_auto: bool = False,
) -> str:
    """Classify a single transaction into an expense category.

    Args:
        description: Raw transaction description.
        transaction_type: One of EXPENSE, INCOME, or REFUND.
        existing_category: Optional pre-assigned/manual category from source data.
        custom_rules: Optional additional keyword mappings per category.
        force_auto: When True, ignores existing_category and re-runs keyword rules.

    Returns:
        Category name string. Returns 'Income' for INCOME transactions and
        'Uncategorised' when an EXPENSE/REFUND cannot be matched.
    """
    tx_type = (transaction_type or "EXPENSE").strip().upper()
    if tx_type == "INCOME":
        return INCOME_CATEGORY

    if not force_auto and existing_category:
        cleaned_cat = str(existing_category).strip()
        # Preserve valid manual categories (except Uncategorised, which we try to classify)
        for valid in VALID_CATEGORIES:
            if cleaned_cat.lower() == valid.lower() and valid != "Uncategorised":
                return valid

    clean_desc = normalize_description(description)
    if not clean_desc:
        return "Uncategorised"

    text_lower = clean_desc.lower()

    # Check custom rules first so user overrides take precedence
    if custom_rules:
        for category, keywords in custom_rules.items():
            for kw in keywords:
                if _keyword_matches(text_lower, kw):
                    return category

    for category, keywords in DEFAULT_KEYWORD_RULES.items():
        for kw in keywords:
            if _keyword_matches(text_lower, kw):
                return category

    return "Uncategorised"


def categorise_dataframe(
    df,
    description_col: str = "description",
    type_col: str = "transaction_type",
    category_col: str = "category",
    custom_rules: Optional[Dict[str, Iterable[str]]] = None,
    force_auto: bool = False,
):
    """Apply automatic categorisation across a Pandas DataFrame and return a copy."""
    result = df.copy()
    has_existing = category_col in result.columns
    has_type = type_col in result.columns

    categories: List[str] = []
    for _, row in result.iterrows():
        desc = row.get(description_col, "")
        tx_type = row.get(type_col, "EXPENSE") if has_type else "EXPENSE"
        existing = row.get(category_col) if has_existing else None
        categories.append(
            categorise_transaction(
                description=desc,
                transaction_type=str(tx_type),
                existing_category=existing,
                custom_rules=custom_rules,
                force_auto=force_auto,
            )
        )

    result[category_col] = categories
    return result
