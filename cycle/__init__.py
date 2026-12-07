"""Stage 4, cycle: trend and cycle of Peru's real GDP.

``uc_gap`` estimates the UC-SV[c]-COVID trend-cycle model (``ucsv``, a port of
the authors' MATLAB toolbox) on the seasonally adjusted GDP extended with the
published nowcast and BVAR fan, and returns the output gap and potential growth
with their bands. ``pipeline/stages/cycle.py`` writes it into every run.
"""
