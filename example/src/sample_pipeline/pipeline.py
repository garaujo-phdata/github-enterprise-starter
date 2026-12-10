from collections import defaultdict


def clean_orders(rows: list[dict]) -> list[dict]:
    """Drop rows without a customer or with a non-positive amount; normalise the customer id."""
    cleaned = []
    for row in rows:
        customer = str(row.get("customer_id") or "").strip().upper()
        amount = row.get("amount")
        if not customer or not isinstance(amount, int | float) or amount <= 0:
            continue
        cleaned.append({"customer_id": customer, "amount": float(amount)})
    return cleaned


def revenue_by_customer(rows: list[dict]) -> dict[str, float]:
    """Return total amount per customer, rounded to 2 decimals."""
    totals: dict[str, float] = defaultdict(float)
    for row in clean_orders(rows):
        totals[row["customer_id"]] += row["amount"]
    return {customer: round(total, 2) for customer, total in sorted(totals.items())}
