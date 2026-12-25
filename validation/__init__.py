"""Independent Python validation of the Ecolab scientific core.

This package is a *second implementation*, written from the published model
equations rather than by translating the JavaScript. It exists to answer a
question the JavaScript test suite cannot answer on its own: are the numerical
results reproducible in a different language, with different libraries, a
different optimizer, and an independently written likelihood/profile-likelihood
layer?

Scope and honesty boundaries
----------------------------
* Nothing here imports or executes the JavaScript modules. Agreement is
  established numerically (see ``numerical_benchmark``) and against the
  versioned result files under ``data/examples``.
* Passing these checks supports *numerical and statistical* reproducibility.
  It says nothing about strain/medium condition match, experimental
  generalisation, clinical validity, or the correctness of the transferred
  drug parameters.
* The package only reads repository data. It never writes into ``src/``,
  ``data/`` or the web build.
"""

__all__ = ["__version__"]

__version__ = "1.10.0"
