# External parity check: HC3 sandwich covariance, per-parameter inflation factors and
# the scalar Hartung-Knapp factor, computed independently with numDeriv in R.
# Usage: Rscript research-audit/check_hc3.R <cases.json> <out.json>
args <- commandArgs(trailingOnly=TRUE)
lib <- Sys.getenv("ECOLAB_R_LIB", "")
if (nzchar(lib)) .libPaths(c(strsplit(lib, .Platform$path.sep)[[1]], .libPaths()))
if (!requireNamespace("jsonlite", quietly=TRUE)) stop("jsonlite required")
library(jsonlite)
SIGN <- c(1, -1, 1, 1)
predict_regoes <- function(c, z) {
  a <- exp(z[1]); b <- -exp(z[2]); k <- exp(z[3]); m <- exp(z[4])
  q <- plogis(k * log(c / m) - log(-b / a))
  a * (1 - q) + b * q
}
cases <- fromJSON(args[[1]], simplifyVector=FALSE)
out <- list()
for (nm in names(cases)) {
  cs <- cases[[nm]]
  c <- as.numeric(unlist(cs$c)); y <- as.numeric(unlist(cs$y)); w <- as.numeric(unlist(cs$w)); z <- as.numeric(unlist(cs$z))
  n <- length(y); p <- 4
  J <- numDeriv::jacobian(function(zz) w * (predict_regoes(c, zz) - y), z)
  e <- as.numeric(w * (predict_regoes(c, z) - y))
  A <- t(J) %*% J; Ainv <- solve(A)
  h <- pmin(pmax(diag(J %*% Ainv %*% t(J)), 0), 1 - 1e-8)
  meat <- t(J) %*% ((e / (1 - h))^2 * J)
  V <- Ainv %*% meat %*% Ainv
  s2 <- sum(e^2) / (n - p)
  q <- diag(V) / (diag(Ainv) * s2)
  hksj <- sum(e^2 / (1 - h)) / sum(e^2)
  se_z <- sqrt(diag(Ainv) * s2)
  out[[nm]] <- list(hc3_factors=as.numeric(q), hksj_factor=hksj, se_z=as.numeric(se_z),
                    cov=as.numeric(s2 * Ainv), condition_number=kappa(A, exact=TRUE))
}
write_json(out, args[[2]], digits=15, auto_unbox=TRUE, null="null")
cat("HC3 cases checked:", length(out), "\n")
