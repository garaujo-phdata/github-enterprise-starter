"""Demo job: totals of fixed synthetic sales data by business unit.

The business logic (totals_by_unit, check_totals, format_report) is plain Python and runs
anywhere. Databricks only runs this file as a script (spark_python_task); main() is the
whole execution layer and needs no Spark session. Exit code is nonzero if results are wrong,
so a successful job run is itself the verification.
"""

import sys
from dataclasses import dataclass
from decimal import Decimal

# (reporting_period, business_unit, transactions, revenue). Same data as examples/snowflake-cd.
SALES = (
    ("2025-01-01", "Retail", 100, Decimal("12000.00")),
    ("2025-01-01", "Wholesale", 40, Decimal("30000.00")),
    ("2025-02-01", "Retail", 120, Decimal("14400.00")),
    ("2025-02-01", "Wholesale", 50, Decimal("37500.00")),
)

# Expected result, kept separate from the code under test.
EXPECTED = {
    "Retail": (220, Decimal("26400.00")),
    "Wholesale": (90, Decimal("67500.00")),
}


@dataclass(frozen=True)
class UnitTotal:
    business_unit: str
    transactions: int
    revenue: Decimal


def totals_by_unit(rows=SALES) -> list[UnitTotal]:
    """Sum transactions and revenue per business unit, sorted by unit name."""
    acc: dict[str, tuple[int, Decimal]] = {}
    for _period, unit, transactions, revenue in rows:
        count, total = acc.get(unit, (0, Decimal("0.00")))
        acc[unit] = (count + transactions, total + revenue)
    return [UnitTotal(unit, count, total) for unit, (count, total) in sorted(acc.items())]


def check_totals(totals: list[UnitTotal], expected=EXPECTED) -> list[str]:
    """Return a list of mismatch descriptions; empty means the results are correct."""
    actual = {t.business_unit: (t.transactions, t.revenue) for t in totals}
    problems = []
    for unit in sorted(set(expected) | set(actual)):
        if actual.get(unit) != expected.get(unit):
            problems.append(f"{unit}: expected {expected.get(unit)}, got {actual.get(unit)}")
    return problems


def format_report(totals: list[UnitTotal]) -> str:
    lines = [f"{'business_unit':<15}{'transactions':>14}{'revenue':>14}"]
    lines += [f"{t.business_unit:<15}{t.transactions:>14}{t.revenue:>14.2f}" for t in totals]
    return "\n".join(lines)


def main() -> int:
    totals = totals_by_unit()
    print(format_report(totals))
    problems = check_totals(totals)
    for problem in problems:
        print(f"MISMATCH {problem}", file=sys.stderr)
    print("VERIFICATION FAILED" if problems else "VERIFICATION PASSED")
    return 1 if problems else 0


if __name__ == "__main__":
    # Raise rather than sys.exit(1): an uncaught exception fails a Databricks task unambiguously.
    if main() != 0:
        raise RuntimeError("Sales totals verification failed")
