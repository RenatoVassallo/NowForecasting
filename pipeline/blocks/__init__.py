"""Production block builders: pure Python, no notebook execution.

One upstream block remains: the China satellite, whose path anchors China's
unpublished quarter in the Peru BVAR fan (``pipeline.stages.forecast.var_fan``)
and supplies the China presets of the scenario tool. It rebuilds its published
object from source data and returns ``(DataFrame, report_lines, path)`` under
the contract

    quarter, h, source, centre, mode, s, gamma, sigma_left, sigma_right, lo*, hi*

where ``(s, gamma)`` are the two-piece-normal scale and skew fitted to the
block's own real-time errors.
"""

from .china import build as build_china

__all__ = ["build_china", "BLOCKS"]

# name -> (builder, feeds)
BLOCKS = {
    "china": (build_china, ("peru BVAR fan",)),
}
