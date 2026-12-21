# External cross-check of the EcoLab two-stage engine against R's nls().
# Usage: Rscript work/check_r_nls.R <csv> <json_out>
args <- commandArgs(trailingOnly = TRUE)
csv_path <- args[1]; out_path <- args[2]
d <- read.csv(csv_path, stringsAsFactors = FALSE)
stopifnot(all(d$censoring == "none"))
g <- split(d, d$group)
st1 <- do.call(rbind, lapply(g, function(x) {
  fit <- lm(log10_cfu_ml ~ time_h, data = x)
  t <- x$time_h; sxx <- sum((t - mean(t))^2); m <- nrow(x)
  data.frame(group = x$group[1], c = x$concentration_mg_l[1],
             slope = unname(coef(fit)[2]),
             v = sum(resid(fit)^2) / (m - 2) / sxx, df = m - 2, sxx = sxx)
}))
f <- function(c, la, lb, lk, lm) {
  q <- plogis(exp(lk) * (log(c) - lm) - (lb - la))
  exp(la) * (1 - q) - exp(lb) * q
}
lo <- log(c(0.001, 0.001, 0.1, 0.001)); hi <- log(c(5, 20, 8, 100))
start <- list(la = log(0.4), lb = log(1.2), lk = log(1.4), lm = log(1.0))
fit_one <- function(w) {
  nls(slope ~ f(c, la, lb, lk, lm), data = st1, start = start,
      weights = w, algorithm = "port", lower = lo, upper = hi,
      control = nls.control(maxiter = 500, tol = 1e-12, warnOnly = TRUE))
}
fit_ols <- fit_one(rep(1, nrow(st1)))
fit_wls <- fit_one(1 / st1$v)
params <- function(fit) exp(coef(fit))
ci_ols <- tryCatch({
  pr <- profile(fit_ols, alphamax = 0.01)
  ci <- confint(pr, level = 0.95)
  # confint on profile.nls returns matrix in original parameter scale? convert
  exp(ci)
}, error = function(e) NULL)
cat("OLS params:", sprintf("%.10f", params(fit_ols)), "\n")
cat("WLS params:", sprintf("%.10f", params(fit_wls)), "\n")
if (!is.null(ci_ols)) {
  cat("OLS profile CI (exp scale):\n"); print(ci_ols)
} else cat("profile CI failed\n")
write_result <- function(path, fit_ols, fit_wls, ci_ols) {
  con <- file(path, "w")
  on.exit(close(con))
  writeLines("kind,param,value", con)
  for (nm in c("la", "lb", "lk", "lm")) writeLines(sprintf("ols,%s,%.15g", nm, exp(coef(fit_ols)[nm])), con)
  for (nm in c("la", "lb", "lk", "lm")) writeLines(sprintf("wls,%s,%.15g", nm, exp(coef(fit_wls)[nm])), con)
  writeLines(sprintf("sse_ols,,%.15g", sum(resid(fit_ols)^2)), con)
  writeLines(sprintf("sse_wls,,%.15g", sum(resid(fit_wls)^2)), con)
  if (!is.null(ci_ols)) {
    for (j in 1:4) {
      writeLines(sprintf("ci_lo,%s,%.15g", c("la","lb","lk","lm")[j], ci_ols[j, 1]), con)
      writeLines(sprintf("ci_hi,%s,%.15g", c("la","lb","lk","lm")[j], ci_ols[j, 2]), con)
    }
  }
}
write_result(out_path, fit_ols, fit_wls, ci_ols)
