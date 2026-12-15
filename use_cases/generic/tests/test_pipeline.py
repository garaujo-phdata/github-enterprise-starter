from sample_pipeline.pipeline import clean_orders, revenue_by_customer


def test_clean_orders_normalises_customer_id():
    assert clean_orders([{"customer_id": " ab ", "amount": 3}]) == [
        {"customer_id": "AB", "amount": 3.0}
    ]


def test_clean_orders_drops_invalid_rows():
    rows = [
        {"customer_id": "", "amount": 5},
        {"customer_id": None, "amount": 5},
        {"customer_id": "A", "amount": 0},
        {"customer_id": "A", "amount": "7"},
        {"customer_id": "A"},
    ]
    assert clean_orders(rows) == []


def test_revenue_by_customer_sums_and_sorts():
    rows = [
        {"customer_id": "b", "amount": 1.25},
        {"customer_id": "a", "amount": 2},
        {"customer_id": "B", "amount": 1.25},
    ]
    assert revenue_by_customer(rows) == {"A": 2.0, "B": 2.5}


def test_revenue_by_customer_empty():
    assert revenue_by_customer([]) == {}
