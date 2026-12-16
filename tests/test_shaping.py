import pytest

from africapep_mcp.shaping import compare_dob, shape_countries, shape_profile


@pytest.mark.parametrize("query,stored,expected", [
    (None, "1960-05-01", None),
    ("1960-05-01", None, "unknown"),
    ("1960-05-01", "1960-05-01", "exact"),
    ("1960", "1960-05-01", "year"),
    ("1960-07-09", "1960-01-01", "year"),
    ("1961", "1960-05-01", "mismatch"),
    ("1960-05-01", "garbage", "unknown"),
])
def test_compare_dob(query, stored, expected):
    assert compare_dob(query, stored) == expected


def test_profile_keeps_all_positions():
    raw = {"id": "x", "full_name": "Y", "positions": [{"title": str(i)} for i in range(12)]}
    assert len(shape_profile(raw)["positions"]) == 12


def test_countries_drops_flags():
    out = shape_countries({"countries": [{"code": "GH", "name": "Ghana", "flag": "X", "region": "W", "pep_count": 1}]})
    assert "flag" not in out["countries"][0]
    assert out["total_countries"] == 1
