"""Provisional BCRP values: fill only what BCRPData lacks, report every cell."""

import pandas as pd
import pytest

from data.sources import bcrp
from data.sources.base import SourceError

HEAD = "code,period,value,source,url,published\n"


def test_fill_only_missing_and_report(tmp_path):
    p = tmp_path / "prov.csv"
    p.write_text(HEAD + "PD1,2026-10,1.0,Nota,https://b.pe/n.pdf,2026-12-07\n"
                        "PD1,2026-11,46.1,Nota,https://b.pe/n.pdf,2026-12-07\n"
                        "PD9,2026-11,9.9,Nota,https://b.pe/n.pdf,2026-12-07\n")
    m = pd.DataFrame({"exp": [49.52, None]}, index=pd.to_datetime(["2026-10-01", "2026-11-01"]))
    out, applied = bcrp.provisional_fill(m, {"PD1": "exp"}, p)
    assert out.loc["2026-10-01", "exp"] == 49.52          # the portal's value wins
    assert out.loc["2026-11-01", "exp"] == 46.1
    assert [a["period"] for a in applied] == ["2026-11"]   # PD9 is not in the panel


def test_a_month_beyond_the_index_is_added(tmp_path):
    p = tmp_path / "prov.csv"
    p.write_text(HEAD + "PD1,2026-12,50.0,Nota,https://b.pe/n.pdf,2027-01-07\n")
    m = pd.DataFrame({"exp": [49.5]}, index=pd.to_datetime(["2026-11-01"]))
    out, applied = bcrp.provisional_fill(m, {"PD1": "exp"}, p)
    assert out.index.max() == pd.Timestamp("2026-12-01") and len(applied) == 1


def test_rows_need_a_source_url(tmp_path):
    p = tmp_path / "prov.csv"
    p.write_text(HEAD + "PD1,2026-11,46.1,Nota,,2026-12-07\n")
    with pytest.raises(SourceError):
        bcrp.read_provisional(p)
