"""Numerical benchmarks for the analytic core."""

from .run import (
    analytic_vs_numerical_integration,
    boundary_semantics,
    closed_form_versus_piecewise,
    compositional_invariance,
    javascript_cross_check,
    log_odds_versus_fraction_form,
    od_layer_crosscheck,
    pharmacodynamic_invariants,
    run_numerical_benchmark,
)

__all__ = [
    "analytic_vs_numerical_integration",
    "boundary_semantics",
    "closed_form_versus_piecewise",
    "compositional_invariance",
    "javascript_cross_check",
    "log_odds_versus_fraction_form",
    "od_layer_crosscheck",
    "pharmacodynamic_invariants",
    "run_numerical_benchmark",
]
