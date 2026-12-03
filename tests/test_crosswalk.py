"""The crosswalk file must be internally consistent and the matching logic must be exact."""

import pandas as pd

from heli import crosswalk, faa


def test_crosswalk_file_is_valid():
    assert crosswalk.validate(crosswalk.load_rules()) == []


def test_every_faa_category_used_by_crosswalk_exists():
    cats = {c for cs in crosswalk.segment_categories(crosswalk.load_rules()).values() for c in cs}
    assert cats <= set(faa.USE_CATEGORIES[1:])


def test_no_faa_category_is_shared_by_two_segments():
    # otherwise the same hours would be counted in two denominators
    seen = {}
    for seg, cats in crosswalk.segment_categories(crosswalk.load_rules()).items():
        for c in cats:
            assert c not in seen, f"{c} used by {seen.get(c)} and {seg}"
            seen[c] = seg


def test_first_matching_rule_wins():
    df = pd.DataFrame(
        {
            "far_part": ["135", "135", "091", "091", "133", "133", None],
            "type_fly": [None, None, "POSI", "POSI", "FIRF", None, "XYZ"],
            "air_medical": ["Y", "N", "Y", "N", "N", "N", None],
            "site_seeing": ["N", "N", "N", "N", "N", "N", None],
        }
    )
    out = crosswalk.apply(df)
    assert out.mission_segment.tolist() == [
        "AIR_MED",  # air-medical flag beats Part 135
        "BUSINESS_CHARTER",  # plain Part 135 = air taxi
        "AIR_MED",  # EMS positioning leg stays air medical
        "OTHER",  # other positioning legs -> FAA 'Other'
        "AERIAL_APP",  # firefighting beats Part 133
        "EXTERNAL_LOAD",
        "UNMAPPED",
    ]
