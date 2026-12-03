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
