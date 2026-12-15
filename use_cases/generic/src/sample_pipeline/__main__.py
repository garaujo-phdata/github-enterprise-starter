from sample_pipeline.pipeline import revenue_by_customer

SAMPLE_ORDERS = [
    {"customer_id": "c1", "amount": 10.5},
    {"customer_id": " C1 ", "amount": 4.5},
    {"customer_id": "c2", "amount": 20},
    {"customer_id": "", "amount": 99},
    {"customer_id": "c3", "amount": -5},
]

if __name__ == "__main__":
    for customer, total in revenue_by_customer(SAMPLE_ORDERS).items():
        print(f"{customer}: {total}")
