"""The output-gap band level travels with the UC payload (60 since 2026-12-05)."""
from products import uc_gap
from products.site_export import gap_level


def test_uc_quantiles_are_the_central_band():
    lv = uc_gap.LV
    assert set(lv) == {f"lo{uc_gap.GAP_LEVEL}", "median", f"hi{uc_gap.GAP_LEVEL}"}
    assert abs(lv[f"hi{uc_gap.GAP_LEVEL}"] - lv[f"lo{uc_gap.GAP_LEVEL}"] - uc_gap.GAP_LEVEL / 100) < 1e-12


def test_gap_level_reads_the_payload():
    assert gap_level({"bands": [60]}) == 60
    assert gap_level({}) == 68          # payloads written before the switch
