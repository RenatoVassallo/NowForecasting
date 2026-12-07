"""Research code the notebooks use and production never imports.

The model ladder and monthly-target workflow of the early horse races
(``ladder``, ``monthly_target``, ``appconfig``, ``panel``), the cross-run
robustness grids (``robustness``), the information-environment analysis and the
house plotting style (``information``, ``plots``, ``factors``, ``boe_plots``,
``boe_fan``). Kept versioned as the base for new targets; a production stage that
needs one of them moves it into its stage package first.
"""
