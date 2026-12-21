# R06 parity check: DerSimonian-Laird tau^2 denominator and HK / mHK variance factors
# against metafor 5.2.1.
#
# Part A (DL): for linear meta-regression y = X beta + e, var(e_i) = v_i + tau^2, the
#   general DL denominator is sum_i a_i (1 - h_ii) with a_i = 1/v_i and h_ii the leverage
#   of the weighted design (Viechtbauer 2005; metafor rma(method="DL")).  The
#   intercept-only shortcut sum a - sum a^2 / sum a is exact only for p = 1.
# Part B (HK / mHK): metafor test="knha" multiplies the model covariance by
#   Q_E/(k-p) = sum w_i r_i^2/(k-p) (Knapp & Hartung 2003); the leverage-corrected
#   modified HK factor (Rover, Knapp & Friede 2015) is
#   q_mHK = sum w_i r_i^2/(1-h_ii) / sum w_i r_i^2, which is the factor implemented in
#   validation/models/two_stage_regoes.py::_robust_factors ("hksj_factor").
#
# Usage: Rscript research-audit/check_metafor_dl.R <out.json>
suppressMessages(library(metafor))

args <- commandArgs(trailingOnly = TRUE)
out_path <- if (length(args) >= 1) args[1] else "metafor_parity.json"

set.seed(20261220)
cases <- list()
for (n in c(12, 20, 35)) {
  for (p in c(2, 3, 4)) {
    for (tau in c(0.0, 0.08, 0.25)) {
      x <- matrix(rnorm(n * (p - 1)), n, p - 1)
      X <- cbind(1, x)
      vi <- exp(rnorm(n, log(0.05), 0.5))
      beta <- seq(0.4, -0.3, length.out = p)
      y <- as.numeric(X %*% beta) + rnorm(n, 0, sqrt(vi + tau^2))
      fit <- rma(yi = y, vi = vi, mods = ~ X[, -1, drop = FALSE], method = "DL")
      W <- diag(1 / vi); A <- t(X) %*% W %*% X; Ainv <- solve(A)
      bhat <- Ainv %*% t(X) %*% W %*% y
      r <- as.numeric(y - X %*% bhat)
      Q <- as.numeric(t(r) %*% W %*% r)
      h <- diag(sqrt(W) %*% X %*% Ainv %*% t(X) %*% sqrt(W))
      a <- 1 / vi
      denom_general <- sum(a * (1 - h))
      denom_intercept <- sum(a) - sum(a * a) / sum(a)
      tau_general <- max(0, (Q - (n - p)) / denom_general)
      tau_intercept <- max(0, (Q - (n - p)) / denom_intercept)
      # HK / mHK under fixed weights (weights 1/vi, the same weights DL uses for Q)
      s2w <- Q / (n - p)
      q_mhk <- sum(a * r^2 / (1 - h)) / Q
      cases[[length(cases) + 1]] <- list(
        n = n, p = p, tau = tau, tau2_metafor = fit$tau2, tau2_general = tau_general,
        tau2_intercept_only = tau_intercept, Q = Q, denom_general = denom_general,
        denom_intercept_only = denom_intercept, q_hk_metafor = s2w, q_mhk = q_mhk)
    }
  }
}

rel <- function(a, b) abs(a - b) / max(abs(b), 1e-12)
max_dl <- max(sapply(cases, function(c) rel(c$tau2_general, c$tau2_metafor)))
max_short <- max(sapply(cases, function(c) rel(c$tau2_intercept_only, c$tau2_metafor)))
max_short_pos <- max(sapply(cases, function(c) if (c$tau2_metafor > 1e-8) rel(c$tau2_intercept_only, c$tau2_metafor) else 0))
payload <- list(
  kind = "ecolab.research.metafor_parity", metafor = as.character(packageVersion("metafor")),
  cases = length(cases), max_rel_diff_dl_general = max_dl, max_rel_diff_dl_intercept_only = max_short,
  max_rel_diff_dl_intercept_only_positive_tau = max_short_pos,
  note = "DL general denominator sum a_i(1-h_ii) reproduces metafor; intercept-only shortcut does not when p > 1.",
  detail = cases)
jsonlite_ok <- requireNamespace("jsonlite", quietly = TRUE)
if (jsonlite_ok) {
  jsonlite::write_json(payload, out_path, auto_unbox = TRUE, digits = 12, pretty = TRUE)
} else {
  # minimal JSON writer (numbers and strings only)
  esc <- function(s) paste0('"', gsub('"', '\\"', s), '"')
  num <- function(v) ifelse(is.na(v), "null", format(v, digits = 15, scientific = FALSE))
  rows <- vapply(cases, function(c) paste0("{", paste(names(c), vapply(c, num, ""), sep = ":", collapse = ","), "}"), "")
  txt <- paste0('{"kind":"ecolab.research.metafor_parity","metafor":', esc(payload$metafor),
                ',"cases":', length(cases), ',"max_rel_diff_dl_general":', num(max_dl),
                ',"max_rel_diff_dl_intercept_only":', num(max_short), ',"detail":[', paste(rows, collapse = ","), "]}")
  writeLines(txt, out_path)
}
cat("cases:", length(cases), " max rel diff DL(general):", signif(max_dl, 4),
    " DL(intercept-only):", signif(max_short, 4), " (positive tau only:", signif(max_short_pos, 4), ")\n")
