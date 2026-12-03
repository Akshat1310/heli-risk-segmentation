"""Download raw source files (if missing) and record a snapshot of exactly what we have.

`python -m heli download-check`:
  1. For every source in SOURCES, download it into data/raw/<folder>/ if it is not there yet.
     Files already present are never re-downloaded, so the snapshot stays frozen.
  2. Compute size + SHA-256 of every file and rewrite data/SNAPSHOT.md.
  3. If a file is missing and cannot be downloaded (site blocks scripts), print the exact URL
     and folder so a person can save it by hand, and return a non-zero exit code.

SHA-256 is a fingerprint of the file's bytes: if anyone else downloads a file with the same
hash, they have exactly the same data we analysed.
"""

from __future__ import annotations

import hashlib
import json
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from heli.config import RAW_DATA_DIR, REPO_ROOT

NTSB_BASE = "https://data.ntsb.gov/avdata/FileDirectory/DownloadFile?fileID="

# Generic client name: we do not send personal details to outside services.
USER_AGENT = "Mozilla/5.0 (compatible; heli-risk-segmentation research download)"


@dataclass(frozen=True)
class Source:
    folder: str  # sub-folder of data/raw
    filename: str
    url: str
    note: str


SOURCES: list[Source] = [
    Source(
        "ntsb",
        "avall.zip",
        NTSB_BASE + "avall.zip",
        "NTSB accident database 2008-present (MS Access MDB inside)",
    ),
    Source(
        "ntsb",
        "Pre2008.zip",
        NTSB_BASE + "Pre2008.zip",
        "NTSB 1982-2007 database; used ONLY for 2005-2007 counts (Q4 replication)",
    ),
    Source(
        "ntsb", "eadmspub.pdf", NTSB_BASE + "eadmspub.pdf", "Data dictionary / schema for avall"
    ),
    Source(
        "ntsb",
        "eadmspub_legacy.pdf",
        NTSB_BASE + "eadmspub_legacy.pdf",
        "Data dictionary for the legacy (pre-2008) coding",
    ),
    Source("ntsb", "codman.pdf", NTSB_BASE + "codman.pdf", "NTSB coding manual"),
    Source(
        "ntsb",
        "MDB_Release_Notes.pdf",
        NTSB_BASE + "MDB_Release_Notes.pdf",
        "Release notes for the MDB files",
    ),
]

# FAA General Aviation and Part 135 Activity Survey, Chapter 3 ("Primary and Actual Use"):
# Table 3.2 = hours flown by actual use x aircraft type, with % standard errors.
# URLs differ by year (FAA moved files several times); each was read off the CY page
# https://www.faa.gov/data_research/aviation_data_statistics/general_aviation/cy<YEAR>.
# There is NO 2011 survey. 2005-2010 and 2012 are legacy .xls files (2006-2009 are served
# from extension-less URLs but are .xls bytes).
FAA = "https://www.faa.gov"
FAA_GA = FAA + "/sites/faa.gov/files/data_research/aviation_data_statistics/general_aviation"
FAA_CH3_URLS: dict[int, str] = {
    2005: f"{FAA_GA}/cy2005/FAA_2005_3.xls",
    2006: f"{FAA}/2006_GA_Survey_Chapter_3",
    2007: f"{FAA}/2007_GA_Survey_Chapter_3",
    2008: f"{FAA}/2008_GA_Survey_Chapter_3",
    2009: f"{FAA}/2009_GA_Survey_Chapter_3",
    2010: f"{FAA_GA}/cy2010/2010_GA_Survey_Chapter3_23DEC2011V3.xls",
    2012: f"{FAA_GA}/cy2012/2012-GA-Survey-Chapter-3-Tables-16Dec2013-V2.xls",
    2013: f"{FAA_GA}/cy2013/2013_GA_Survey_Chapter_3_Tables.xlsx",
    2014: f"{FAA_GA}/cy2014/2014-GA-Survey-Chapter-3-Tables_org.xlsx",
    2015: f"{FAA_GA}/cy2015/2015_GA_Survey_Chapter_3_Tables_16SEP2016V2.xlsx",
    2016: f"{FAA}/media/72656",
    2017: f"{FAA_GA}/cy2017/2017_GA_Survey_Chapter3_Tables_3Dec2018_508_Compliant_V1.xlsx",
    2018: f"{FAA_GA}/cy2018/2018GASurvey_Chapter_3_Tables_508_Compliant_12DEC2019V1_(002)-1.xlsx",
    2019: f"{FAA_GA}/cy2019/2019GASurvey_Chapter_3_Tables_508_Compliant_24NOV2020V1.xlsx",
    2020: f"{FAA_GA}/cy2020/2020GASurvey_Chapter_3_Tables_508_Compliant_03DEC2021V1.xlsx",
    2021: f"{FAA}/sites/faa.gov/files/2021GASurveyCh3_508Compliant_17JAN2023V1.xlsx",
    2022: f"{FAA}/sites/faa.gov/files/2022GASurveyCh3_508Compliant_08DEC2023V1.xlsx",
    2023: f"{FAA}/sites/faa.gov/files/2023GASurveyCh3_508Compliant_04DEC2024V1.xlsx",
    2024: f"{FAA}/data_research/aviation_data_statistics/general_aviation/cy2024/"
    "2024GASurveyCh3.xlsx",
}
# legacy .xls years (file extension we save under; the parser picks the reader from it)
FAA_XLS_YEARS = {2005, 2006, 2007, 2008, 2009, 2010, 2012}

SOURCES += [
    Source(
        "faa",
        f"cy{y}_ch3.{'xls' if y in FAA_XLS_YEARS else 'xlsx'}",
        url,
        f"FAA GA & Part 135 Activity Survey CY{y}, Chapter 3 (Table 3.2 hours by actual use)",
    )
    for y, url in FAA_CH3_URLS.items()
]

SOURCES.append(
    Source(
        "faa",
        "cy2024_appendix_b.pdf",
        f"{FAA}/data_research/aviation_data_statistics/general_aviation/cy2024/"
        "2024GASurveyAppendixBDocuments.pdf",
        "FAA survey CY2024 Appendix B: questionnaire + definitions of use categories",
    )
)

# D-003: there is no 2011 survey. FAA's own 2011 rotorcraft-hours estimate is in the
# FAA Aerospace Forecast FY2013-2033, Table 29 (printed p.121). The figure is transcribed
# into reference/faa_hours_2011_forecast.csv; this entry keeps the source PDF hashed.
SOURCES.append(
    Source(
        "faa",
        "aerospace_forecast_fy2013_2033.pdf",
        "https://rosap.ntl.bts.gov/view/dot/59850/dot_59850_DS1.pdf",
        "FAA Aerospace Forecast FY2013-2033; Table 29 gives the 2011 rotorcraft-hours "
        "estimate (D-003)",
    )
)

# Files that people save by hand (e.g. FAA tables) are listed in this JSON so they
# still get hashed into SNAPSHOT.md. Format: [{"folder", "filename", "url", "note"}].
MANUAL_SOURCES_FILE = REPO_ROOT / "reference" / "manual_sources.json"

SNAPSHOT_MD = REPO_ROOT / "data" / "SNAPSHOT.md"
STATE_JSON = RAW_DATA_DIR / "_download_dates.json"  # remembers when each file arrived


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=300) as resp, tmp.open("wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)
    tmp.replace(dest)  # only a complete download gets the real name


def _all_sources() -> list[Source]:
    extra: list[Source] = []
    if MANUAL_SOURCES_FILE.exists():
        extra = [Source(**d) for d in json.loads(MANUAL_SOURCES_FILE.read_text("utf-8"))]
    return SOURCES + extra


def run() -> int:
    state = json.loads(STATE_JSON.read_text("utf-8")) if STATE_JSON.exists() else {}
    missing: list[Source] = []

    for src in _all_sources():
        dest = RAW_DATA_DIR / src.folder / src.filename
        key = f"{src.folder}/{src.filename}"
        if not dest.exists():
            print(f"downloading {key} ...")
            try:
                _download(src.url, dest)
            except Exception as exc:  # noqa: BLE001 - report and continue
                print(f"  FAILED: {exc!r}")
                missing.append(src)
                continue
        state.setdefault(key, datetime.now(UTC).strftime("%Y-%m-%d %H:%M"))

    STATE_JSON.parent.mkdir(parents=True, exist_ok=True)
    STATE_JSON.write_text(json.dumps(state, indent=2), "utf-8")
    _write_snapshot(state)

    if missing:
        print("\nPlease save these by hand (browser), then rerun download-check:")
        for src in missing:
            print(f"  {src.url}\n    -> {RAW_DATA_DIR / src.folder / src.filename}")
        return 1
    print(f"OK: {SNAPSHOT_MD.relative_to(REPO_ROOT)} updated")
    return 0


def _write_snapshot(state: dict[str, str]) -> None:
    rows = []
    for src in _all_sources():
        path = RAW_DATA_DIR / src.folder / src.filename
        if not path.exists():
            continue
        key = f"{src.folder}/{src.filename}"
        rows.append(
            f"| `{key}` | {src.url} | {state.get(key, '?')} | {path.stat().st_size:,} "
            f"| `{sha256(path)}` | {src.note} |"
        )
    header = (
        "# Data snapshot record\n\n"
        "Raw files are not committed (they are gitignored). This file records exactly which\n"
        "version of each source was used, so anyone can verify they have the same bytes.\n"
        "Generated by `python -m heli download-check` - do not edit by hand.\n\n"
        "| File (under data/raw) | Source URL | Downloaded (UTC) | Size (bytes) "
        "| SHA-256 | Notes |\n"
        "|---|---|---|---|---|---|\n"
    )
    SNAPSHOT_MD.write_text(header + "\n".join(rows) + "\n", "utf-8", newline="\n")
