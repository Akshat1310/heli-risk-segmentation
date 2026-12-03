"""Command-line entry point: `python -m heli <step>`.

Windows has no `make`, so this CLI is the single way to run the pipeline.
Steps are filled in phase by phase; a step that is not built yet says which phase builds it.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable


def _not_yet(phase: int) -> Callable[[], int]:
    def _run() -> int:
        print(f"This step is built in Phase {phase} and is not implemented yet.")
        return 2

    return _run


def _env_check() -> int:
    from heli import envcheck

    return envcheck.run()


def _download_check() -> int:
    from heli import download

    return download.run()


def _load_raw() -> int:
    from heli import load_raw

    return load_raw.run()


def _phase1_report() -> int:
    from heli import phase1

    return phase1.run()


def _build_clean() -> int:
    from heli import sqlrun

    return sqlrun.build_clean()


def _build_mart() -> int:
    from heli import sqlrun

    return sqlrun.build_mart()


def _checks() -> int:
    from heli import quality, sqlrun

    code = sqlrun.checks()
    quality.write_reports()  # written even on failure, so the failure can be read
    return code


def _analysis() -> int:
    from heli import analysis

    return analysis.run()


# step name -> function returning an exit code (0 = success)
STEPS: dict[str, Callable[[], int]] = {
    "env-check": _env_check,
    "download-check": _download_check,
    "load-raw": _load_raw,
    "phase1-report": _phase1_report,  # gate reports; superseded by `analysis` later
    "build-clean": _build_clean,
    "build-mart": _build_mart,
    "checks": _checks,
    "analysis": _analysis,
    "export-excel": _not_yet(5),
}

# `all` runs the data pipeline in order (env-check is a setup helper, not part of `all`)
PIPELINE = [
    "download-check",
    "load-raw",
    "build-clean",
    "build-mart",
    "checks",
    "analysis",
    "export-excel",
]


def _run_all() -> int:
    for step in PIPELINE:
        print(f"==> {step}")
        code = STEPS[step]()
        if code != 0:
            print(f"Stopped: step '{step}' returned {code}.")
            return code
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m heli", description=__doc__)
    parser.add_argument("step", choices=[*STEPS, "all"], help="pipeline step to run")
    args = parser.parse_args(argv)
    return _run_all() if args.step == "all" else STEPS[args.step]()


if __name__ == "__main__":
    sys.exit(main())
