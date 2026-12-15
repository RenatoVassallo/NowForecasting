"""INEI's monthly GDP bulletin: the reader, its checks and the fill-only rule."""
import pandas as pd
import pytest

from data.sources import inei_gdp as g
from data.sources.base import SourceError

LAG = pd.Series({g.TOTAL: 195.448, "PN01755AM": 182.798, "PN01758AM": 57.3725,
                 "PN01759AM": 165.732, "PN01763AM": 118.643})      # September 2025
TEXT = """
            Evolución del Índice Mensual de la Producción Nacional: Setiembre 2026
   Economía Total                          100,00        2,43     3,18     3,22
     Agropecuario                            5,97       -5,44     0,73     1,09
 X   Pesca                                   0,74        2,84   -29,40   -21,22
     Minería e Hidrocarburos                14,36       -6,32    -1,84    -1,47
     Manufactura 3/                         16,52        0,72    -0,79     0,17

                  Pesca                              0,01
                  Agropecuario            -0,30                      Variación Mensual
                                                              Setiembre 2026: 2,43%
        Minería e Hidrocarburos           -0,76
Nota: La suma difiere del total porque no considera al rubro de Derechos
   fabril   Sector Fabril Primario          24,95        6,94    -5,64
            Sector Fabril No Primario       75,05       -1,10     0,67
"""
LIST = ('<tr class="impar" id="row_1" rel="/media/x.pdf">\n <td style="a"> 15/12/2026 </td>\n'
        '<td>Informe</td></tr>')


def test_rates_and_identity_reproduce_the_bcrp():
    r = g.parse_text(TEXT, "2026-09")
    assert [r[k] for k in g.RATES] == [2.43, -5.44, 2.84, -6.32, 6.94]
    g._check("2026-09", r, LAG)
    lv = g.levels(r, LAG)
    assert lv[g.TOTAL] == pytest.approx(200.195, abs=0.01)          # BCRPData, 2026-09
    assert lv[g.PRIMARY] == pytest.approx(151.728, abs=0.05)
    assert lv[g.NONPRIMARY] == pytest.approx(216.693, abs=0.05)


def test_another_month_is_refused():
    with pytest.raises(SourceError, match="not for 2026-10"):
        g.parse_text(TEXT, "2026-10")


def test_a_misread_rate_is_refused():
    r = g.parse_text(TEXT.replace("-6,32 ", "-3,32 "), "2026-09")
    with pytest.raises(SourceError, match="imply contributions"):
        g._check("2026-09", r, LAG)


def test_list_gives_the_data_month():
    b = g.list_bulletins(text=LIST)
    assert b.iloc[0].period == "2026-10" and b.iloc[0].url == "https://www.inei.gob.pe/media/x.pdf"


NAMES = {g.TOTAL: "pbim", g.PRIMARY: "pbim_prim", g.NONPRIMARY: "pbim_noprim"}


def _monthly():
    return pd.DataFrame({v: [1.0, 2.0] for v in NAMES.values()},
                        index=pd.to_datetime(["2026-08-01", "2026-09-01"]))


def test_fill_only_months_the_bcrp_lacks(monkeypatch):
    monkeypatch.setattr(g, "list_bulletins", lambda: pd.DataFrame(
        {"period": ["2026-10", "2026-09"], "url": ["u", "u"], "published": pd.Timestamp("2026-12-15")}))
    asked = []

    def rows(missing, bulletins):
        asked.extend(missing)
        return [{"code": c, "period": p, "value": 9.0} for p in missing for c in NAMES]
    monkeypatch.setattr(g, "fill_rows", rows)
    out, applied = g.fill(_monthly(), NAMES)
    assert asked == ["2026-10"] and len(applied) == 3
    assert out.loc["2026-10-01", "pbim"] == 9.0 and out.loc["2026-09-01", "pbim"] == 2.0


def test_a_failure_leaves_the_bcrp_panel(monkeypatch, capsys):
    def boom():
        raise OSError("down")
    monkeypatch.setattr(g, "list_bulletins", boom)
    monkeypatch.setattr(g, "RETRY_WAITS", (0, 0))
    out, applied = g.fill(_monthly(), NAMES)
    assert applied == [] and out.equals(_monthly()) and "not used" in capsys.readouterr().out


def test_a_reading_that_knows_the_quarter_does_not_narrow_the_bands():
    from nowcast.release_cycle import conditional_bands

    q = pd.date_range("2010-03-01", periods=12, freq="QS-MAR")
    rc = pd.DataFrame([{"model": "E", "ref_quarter": t, "days_to_publication": d, "info_index": 0.9,
                        "y_true": 0.0, "y_hat": e} for t in q for d, e in ((-15, 1.0), (-1, 0.0))])
    _, with_it = conditional_bands(rc, "E", collect_pools=True)
    bands, without = conditional_bands(rc, "E", max_lead=-7, collect_pools=True)
    k = max(without)
    assert (with_it[k] == -0.5).all() and (without[k] == -1.0).all()
    assert len(bands) == len(rc)                    # every reading still gets its band
