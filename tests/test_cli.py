"""Smoke tests for the CLI wiring (real analysis tests arrive with each phase)."""

import pytest

from heli.__main__ import PIPELINE, STEPS, main


def test_every_pipeline_step_is_registered():
    assert all(step in STEPS for step in PIPELINE)


def test_unknown_step_is_rejected():
    with pytest.raises(SystemExit):
        main(["not-a-step"])


def test_unbuilt_step_returns_nonzero():
    # a step that is not built yet must not pretend to succeed
    assert main(["export-excel"]) != 0
