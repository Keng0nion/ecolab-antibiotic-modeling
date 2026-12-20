# External parity check: fit the same four-parameter family with drc::LL.4
# (Ritz, Baty, Streibig & Gerhard 2015, PLoS ONE 10:e0146021) and compare point
# NOTE: drc's `weights` are residual standard deviations (objective sum ((y-f)/w)^2),
# (objective sum ((y-f)/weights)^2); passing 1/w reproduces the engine's
# objective sum (w*(y-f))^2 with w = 1/sqrt(v).
# estimates with the Python Regoes engine.  The Regoes function is the LL.4 family
# with lower = psiMin, upper = psiMax, slope = kappa and
# ED50 = zMIC * (-psiMin/psiMax)^(1/kappa).
# Usage: Rscript research-audit/check_drc_ll4.R <cases.json> <out.json>
args <- commandArgs(trailingOnly=TRUE)
lib <- Sys.getenv("ECOLAB_R_LIB", "")
if (nzchar(lib)) .libPaths(c(strsplit(lib, .Platform$path.sep)[[1]], .libPaths()))
suppressMessages(library(drc))
library(jsonlite)
cases <- fromJSON(args[[1]], simplifyVector=FALSE)
out <- list()
for (nm in names(cases)) {
  cs <- cases[[nm]]
  c <- as.numeric(unlist(cs$c)); y <- as.numeric(unlist(cs$y)); w <- as.numeric(unlist(cs$w))
  df <- data.frame(c = c, y = y)
  fit <- try(drm(y ~ c, data = df, weights = 1/w, fct = LL.4(names = c("slope", "lower", "upper", "ed50")),
                 control = drmc(errorm = FALSE, noMessage = TRUE)), silent = TRUE)
  if (inherits(fit, "try-error")) { out[[nm]] <- list(status = "failed"); next }
  p <- coef(fit)
  getp <- function(nm) { i <- grep(paste0("^", nm, ":"), names(p)); if (length(i) == 0) i <- grep(paste0("^", nm, "$"), names(p)); as.numeric(p[i[1]]) }
  slope <- getp("slope"); lower <- getp("lower"); upper <- getp("upper"); ed50 <- getp("ed50")
  # map LL.4 -> Regoes (psiMax, psiMin, kappa, zMIC)
  zmic <- ed50 * (upper / (-lower))^(1 / slope)
  out[[nm]] <- list(status = "ok", psiMax = upper, psiMin = lower, kappa = slope, zMIC = zmic,
                    ed50 = ed50, convergence = fit$fit$convergence)
}
write_json(out, args[[2]], digits = 15, auto_unbox = TRUE, null = "null")
cat("drc", as.character(packageVersion("drc")), "cases checked:", length(out), "\n")
