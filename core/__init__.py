"""The engine every stage rests on: the expanding-window backtest harness
(``backtest``), the Peru panel build and real-time seasonal adjustment
(``preprocess``), subperiod scoring (``scoring``) and the pseudo-real-time
evaluation (``evaluation``: coverage, PIT, Diebold-Mariano). Nothing here is
specific to one stage or target, and ``core`` imports nothing from a stage.

Import the submodules directly (``from core import scoring``).
"""


def set_app_root(path) -> None:
    """Point the engine's data/output paths at one application's directory, so
    every read and write lands in that app's own ``input/`` and ``output/``."""
    from pathlib import Path as _Path

    from . import backtest as _bt
    from . import preprocess as _pp

    root = _Path(path).resolve()
    _pp.INPUT_DIR = root / "input"
    _pp.OUTPUT_DIR = root / "output" / "processed"
    _pp.CACHE_DIR = root / ".cache" / "preprocess"
    _pp.LOCAL_X13 = root / ".cache" / "x13" / "bin" / "x13as"
    _bt.OUTPUT_DIR = root / "output" / "backtests"


__all__ = ["set_app_root"]
