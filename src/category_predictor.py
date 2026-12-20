"""Rule-based expense categorization from description and merchant text."""

from __future__ import annotations

import re
from typing import Optional


# Longer phrases are listed before shorter words in the same category.
RULES = (
    ("income", ("salary", "stipend", "freelance")),
    (
        "food",
        (
            "groceries",
            "grocery",
            "swiggy",
            "zomato",
            "restaurant",
            "pizza",
            "dominos",
            "burger",
            "cafe",
            "food",
        ),
    ),
    (
        "transport",
        ("uber", "ola", "rapido", "metro", "bus", "train", "fuel", "petrol", "diesel"),
    ),
    ("shopping", ("amazon", "flipkart", "myntra", "shopping", "mall")),
    (
        "utilities",
        (
            "electricity",
            "utilities",
            "utility",
            "water bill",
            "internet",
            "wifi",
            "broadband",
            "recharge",
        ),
    ),
    ("bills", ("rent", "bill")),
    (
        "education",
        (
            "college fees",
            "college fee",
            "tuition",
            "college",
            "university",
            "school",
            "udemy",
            "coursera",
            "books",
        ),
    ),
    ("entertainment", ("netflix", "spotify", "hotstar", "cinema", "movie", "gaming")),
)


def _normalize(description: Optional[str], merchant: Optional[str]) -> str:
    text = f"{description or ''} {merchant or ''}".lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return f" {text.strip()} "


def _contains_term(text: str, term: str) -> bool:
    return f" {term} " in text


def predict_category(description: Optional[str], merchant: Optional[str]) -> str:
    text = _normalize(description, merchant)
    if text.strip() == "":
        return "other"

    for category, terms in RULES:
        ordered = sorted(terms, key=len, reverse=True)
        for term in ordered:
            if _contains_term(text, term):
                return category
    return "other"
