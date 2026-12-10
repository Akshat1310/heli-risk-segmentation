"""Smoke tests for the CLI wiring (real analysis tests arrive with each phase)."""

import pytest

from heli.__main__ import PIPELINE, STEPS, main


def test_every_pipeline_step_is_registered():
    assert all(step in STEPS for step in PIPELINE)


def test_unknown_step_is_rejected():
    with pytest.raises(SystemExit):
        main(["not-a-step"])


def test_export_excel_is_last_in_the_pipeline():
    # Excel is built from the output views that `analysis` creates, so it must come after
    assert PIPELINE.index("analysis") < PIPELINE.index("export-excel") == len(PIPELINE) - 1


def test_memo_pdf_is_a_step_but_not_in_the_pipeline():
    # it needs Microsoft Edge, so a data rebuild (`all`) must not depend on it
    assert "memo-pdf" in STEPS and "memo-pdf" not in PIPELINE


def test_memo_html_keeps_tables_and_numbers():
    from heli.memo_pdf import to_html

    html = to_html("| Mission | Rate |\n|---|---|\n| Personal | 24.52 |\n")
    assert "<table>" in html and "24.52" in html and "<meta charset='utf-8'>" in html
