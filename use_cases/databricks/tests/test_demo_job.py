from decimal import Decimal

import demo_job


def test_totals_match_expected_values():
    totals = {t.business_unit: t for t in demo_job.totals_by_unit()}
    assert totals["Retail"].transactions == 220
    assert totals["Retail"].revenue == Decimal("26400.00")
    assert totals["Wholesale"].transactions == 90
    assert totals["Wholesale"].revenue == Decimal("67500.00")


def test_totals_are_sorted_and_deterministic():
    first = demo_job.totals_by_unit()
    assert [t.business_unit for t in first] == ["Retail", "Wholesale"]
    assert first == demo_job.totals_by_unit()


def test_check_totals_passes_on_fixed_data():
    assert demo_job.check_totals(demo_job.totals_by_unit()) == []


def test_check_totals_reports_wrong_and_unexpected_units():
    rows = (*demo_job.SALES, ("2025-03-01", "Online", 1, Decimal("1.00")))
    problems = demo_job.check_totals(demo_job.totals_by_unit(rows))
    assert len(problems) == 1 and problems[0].startswith("Online")


def test_report_is_readable():
    report = demo_job.format_report(demo_job.totals_by_unit())
    assert "Retail" in report and "26400.00" in report
    assert "Wholesale" in report and "67500.00" in report


def test_main_succeeds_and_prints_verdict(capsys):
    assert demo_job.main() == 0
    assert "VERIFICATION PASSED" in capsys.readouterr().out


def test_main_fails_when_results_are_wrong(monkeypatch, capsys):
    monkeypatch.setattr(demo_job, "check_totals", lambda totals: ["forced mismatch"])
    assert demo_job.main() == 1
    assert "VERIFICATION FAILED" in capsys.readouterr().out
