"""Stage 1, data: ingestion and the per-target data interface.

* ``data.sources``: one loader per provider (BCRP, INEI, FRED, NBS, IMF WEO,
  commodities, US surveys) behind one interface, driven by
  ``data/sources/catalog.csv``;
* ``data.targets``: one module per target (``peru_gdp``, ``china``, ``usa``,
  ``copper``, ``commodities``): its panel, transforms, publication delays,
  evaluation windows and, for Peru, the BVAR fan's variables (``VAR_FAN``);
* ``data.panel`` and ``data.transforms``: panel assembly and the YoY family of
  transforms the targets share.

No models live here: model specs are in ``pipeline/config/metadata.py``.
"""
