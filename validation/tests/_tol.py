"""Named numerical tolerances for the validation test suite.

Choose a tolerance from the provenance of the quantity being compared, not by
copying a literal from a neighbouring test.  The ladder is:

* ``CLOSED_FORM`` (1e-12) -- closed-form algebra (OLS/WLS normal equations,
  algebraic identities, deterministic transforms).  Only floating-point
  rounding and last-bit BLAS differences remain, so 1e-12 catches formula
  changes while staying platform-safe.
* ``EXACT`` (1e-14) -- exact algebraic identities and mathematical constants
  (for example ``sqrt(5)`` or F critical values) where no iterative or
  transcendental chain is involved.
* ``MACHINE_EPS_ABS`` (1e-15) -- absolute floor for quantities that are
  mathematically zero (exact-fit residuals, zero covariance entries).
* ``TIGHT`` (1e-10) -- independent recomputation or analytic-vs-numeric checks
  whose reference carries O(1e-11) rounding (finite differences, quadrature).
* ``CROSS_PLATFORM_SERIALIZATION`` (1e-9) -- values that cross a serialization
  or language boundary (JSON/CSV text round-trip, JavaScript/Python parity) or
  deterministic derived baselines that are not optimizer outputs.  Text
  formatting and platform libm differences are O(1e-10), so 1e-9 is the
  cross-platform floor.
* ``BOUNDARY_ABS`` (1e-8) -- absolute tolerance for small or near-zero
  quantities where a relative tolerance is meaningless (variance components at
  the boundary, small absolute differences).
* ``OPTIMIZER_STRICT`` (1e-8) -- same-platform relative regression pin for
  well-conditioned optimizer outputs recorded on the same stack.
* ``OPTIMIZER_TIGHT`` (1e-7) -- same-platform relative regression pin for
  optimizer outputs recorded on the locked stack (same BLAS/LAPACK path).
* ``OPTIMIZER`` (1e-6) -- iterative optimizer outputs (``least_squares``,
  L-BFGS-B, profile likelihood, REML) compared across platforms or stacks.
  Paper Table 12 reports maximum relative parameter differences of 6.2e-6
  (independent SciPy), 5.7e-6 (R ``nls``) and 5.7e-6 (pyPESTO) between
  implementations; 1e-6 is the regression tolerance for optimizer outputs.
  The observed macOS arm64 vs Linux x86_64 drift on the locked stack is
  4.4e-9, well inside this bound.
* ``NUMERICAL`` (1e-5) -- finite-difference derivatives, root finding and
  numerical integration checks.
* ``STATISTICAL`` (1e-4) -- Monte Carlo / simulation / statistical checks
  (coverage, empirical frequencies, bootstrap summaries).
* ``COARSE`` (1e-3) -- coarse simulation or rounded reference values.

Test-specific bounds that are not part of this ladder (for example call-count
tolerances such as ``abs=4`` or interval-width checks such as ``abs=0.1``)
stay local to the test that owns the fixture.  Algorithmic constants such as
the default ``sigma_floor=1e-4`` or exact-zero thresholds (``1e-20``) are not
tolerances and remain explicit at their call sites.
"""

from __future__ import annotations

CLOSED_FORM = 1e-12
EXACT = 1e-14
MACHINE_EPS_ABS = 1e-15
TIGHT = 1e-10
CROSS_PLATFORM_SERIALIZATION = 1e-9
BOUNDARY_ABS = 1e-8
OPTIMIZER_STRICT = 1e-8
OPTIMIZER_TIGHT = 1e-7
OPTIMIZER = 1e-6
NUMERICAL = 1e-5
STATISTICAL = 1e-4
COARSE = 1e-3

__all__ = [
    "CLOSED_FORM",
    "EXACT",
    "MACHINE_EPS_ABS",
    "TIGHT",
    "CROSS_PLATFORM_SERIALIZATION",
    "BOUNDARY_ABS",
    "OPTIMIZER_STRICT",
    "OPTIMIZER_TIGHT",
    "OPTIMIZER",
    "NUMERICAL",
    "STATISTICAL",
    "COARSE",
]
