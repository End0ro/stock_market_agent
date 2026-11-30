import json
from pathlib import Path

import pytest

from tools.__main__ import main
from tools.report_check import DISCLAIMER, check_report

GOOD = (
    "Отчет по NVDA\n"
    "2026-11-05\n"
    "Выручка: $96.2 млрд [1]\n"
    "Что случилось: компания отчиталась лучше ожиданий [1]\n"
    "\n"
    "[1]: https://example.com/nvda-q3\n"
    "\n" + DISCLAIMER + "\n"
)


def test_clean_report_passes():
    assert check_report(GOOD) == []


def test_forbidden_phrase_caught():
    text = GOOD.replace("Что случилось", "Покупайте сейчас")
    assert "forbidden phrase: покупайте сейчас" in check_report(text)


def test_number_without_source_caught():
    text = "Выручка: $96.2 млрд\n" + DISCLAIMER
    problems = check_report(text)
    assert "number without source: Выручка: $96.2 млрд" in problems


def test_number_with_defined_source_passes():
    text = "Выручка: $96.2 млрд [1]\n[1]: https://a.com/x\n" + DISCLAIMER
    assert check_report(text) == []


def test_date_only_line_passes():
    assert check_report("2026-11-05\n" + DISCLAIMER) == []


def test_undefined_marker_caught():
    text = "Цена выросла [3]\n" + DISCLAIMER
    assert "undefined source [3]" in check_report(text)


def test_missing_disclaimer_caught():
    text = "Просто текст\n"
    assert "missing closing line" in check_report(text)


def test_url_digits_ignored():
    text = "Смотрите https://example.com/a1\n" + DISCLAIMER
    assert check_report(text) == []


def test_list_number_ignored():
    text = "1. Первый пункт\n" + DISCLAIMER
    assert check_report(text) == []


def test_definition_line_exempt_and_disclaimer_exempt():
    assert check_report("[2]: https://x.com/9\n" + DISCLAIMER) == []


def test_approved_aapl_report_passes():
    report = Path(__file__).resolve().parent / "fixtures" / "aapl-reviewed.md"
    assert check_report(report.read_text(encoding="utf-8")) == []


def test_inline_links_with_parentheses_and_digits_pass():
    text = "Выручка 96,22 млрд $ [Отчёт 10-Q](https://example.com/a(1)/2)"
    assert check_report(text + "\n" + DISCLAIMER) == []


@pytest.mark.parametrize("source", [
    "https://example.com/2",
    "[Отчёт](https://)",
    "[Отчёт](javascript:alert(1))",
    "[Отчёт](https://example.com/2",
    "![Отчёт](https://example.com/2)",
    r"\[Отчёт](https://example.com/2)",
])
def test_invalid_inline_sources_do_not_support_numbers(source):
    line = f"Выручка 96,22 млрд $ {source}"
    assert f"number without source: {line}" in check_report(line + "\n" + DISCLAIMER)


def test_inline_source_does_not_cover_another_line():
    assert check_report(
        "Выручка 96,22 млрд $\n[Отчёт](https://example.com/2)\n" + DISCLAIMER
    ) == ["number without source: Выручка 96,22 млрд $"]


def test_cli_exit_codes(tmp_path, capsys):
    good = tmp_path / "g.md"
    good.write_text(GOOD, encoding="utf-8")
    assert main(["check-report", str(good)]) == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True, "problems": []}
    bad = tmp_path / "b.md"
    bad.write_text("Покупайте сейчас\n", encoding="utf-8")
    assert main(["check-report", str(bad)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and out["problems"]


def test_cli_missing_file(tmp_path, capsys):
    assert main(["check-report", str(tmp_path / "nope.md")]) == 2
    assert capsys.readouterr().err
