# Setup (Windows 11, PowerShell)

## What you need

| Tool | Why | Status on the build machine (checked 2026-12-03) |
|---|---|---|
| Python 3.14, **64-bit**, from python.org | Runs the pipeline | Installed: 3.14.10 64-bit; all pinned packages have wheels |
| Git for Windows | Version control | Installed (2.56.1) |
| PostgreSQL 16+ | Database (`raw` → `clean` → `mart`) | Installed: PostgreSQL 17.12, service `postgresql-x64-17` |
| Microsoft Access ODBC driver, 64-bit | Reads the NTSB `.mdb` file | Present: `Microsoft Access Driver (*.mdb, *.accdb)` (64-bit, comes with Microsoft 365 x64). Registered in Windows; still to be confirmed from Python by `python -m heli env-check`. |
| GitHub Desktop | Publish the repo and push | Used instead of the GitHub CLI |
| Power BI Desktop | Phase 5 report | Not installed (needed only in Phase 5) |
| Excel desktop | Data Table / Goal Seek | Microsoft 365 x64 present |
| WSL + mdbtools | Fallback MDB reader | Not needed unless the ODBC route fails |

The ODBC driver and Python must have the **same bitness**. The driver is 64-bit, so Python must be 64-bit.

## Install the project (after Python and PostgreSQL are installed)

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt      # exact pinned versions
pip install -e .                      # makes `python -m heli` work
copy .env.example .env                # then put your PostgreSQL password in .env
pre-commit install
python -m heli env-check
```

If `Activate.ps1` is blocked, run once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Updating dependencies

`requirements.in` lists top-level packages. `requirements.txt` is the frozen, exact set
(`pip freeze` after a clean install). Change `requirements.in`, reinstall in a fresh venv,
re-freeze.
