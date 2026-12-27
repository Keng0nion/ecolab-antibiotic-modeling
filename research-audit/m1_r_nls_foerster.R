# M1 external-tool comparison: R stats::nls(algorithm="port") on Foerster stage-two slopes.
#
# Same input, same parameterisation and same box bounds as the EcoLab engine:
#   z = (la, lb, lk, lm) = (ln psiMax, ln |psiMin|, ln kappa, ln zMIC)
#   psi(c) = exp(la) * (1 - q) - exp(lb) * q,
#   q = plogis(exp(lk) * (log(c) - lm) - (lb - la))
#   bounds: psiMax [0.001, 5], |psiMin| [0.001, 20], kappa [0.1, 8], zMIC [0.0001, 100]
# Weights: OLS w = 1; WLS w = 1 / se (so sum(w*(y-f))^2 = sum((y-f)^2 / se^2)).
# Profile intervals: stats::profile.nls + confint(level=0.95), transformed back.
#
# Usage: Rscript m1_r_nls_foerster.R <stage1_input.csv> <out.csv> [OLS,WLS]
args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 2) stop("usage: m1_r_nls_foerster.R <stage1_input.csv> <out.csv> [OLS,WLS]")
in_csv <- args[[1]]; out_csv <- args[[2]]
methods <- if (length(args) >= 3) strsplit(args[[3]], ",")[[1]] else c("OLS", "WLS")
d <- read.csv(in_csv, stringsAsFactors = FALSE)
d$slope <- suppressWarnings(as.numeric(d$slope))
d$se <- suppressWarnings(as.numeric(d$se))
d$dose <- as.numeric(d$dose)

f <- function(c, la, lb, lk, lm) {
  q <- plogis(exp(lk) * (log(c) - lm) - (lb - la))
  exp(la) * (1 - q) - exp(lb) * q
}
lo <- log(c(0.001, 0.001, 0.1, 0.0001))
hi <- log(c(5, 20, 8, 100))
files <- sort(unique(d$file))

make_starts <- function(c, y) {
  qs <- as.numeric(quantile(c, c(0.3, 0.6), names = FALSE))
  grid <- expand.grid(
    la = log(c(0.2, 0.6)),
    lb = log(c(1.0, 4.0)),
    lk = log(c(0.8, 2.0)),
    lm = log(pmax(qs, 1e-8))
  )
  starts <- lapply(seq_len(nrow(grid)), function(i) as.list(grid[i, ]))
  ymax <- max(y); ymin <- min(y)
  starts[[length(starts) + 1]] <- list(
    la = log(min(max(ymax, 0.05), 4.9)),
    lb = log(min(max(-ymin, 0.05), 19.0)),
    lk = log(1.0),
    lm = log(median(c))
  )
  starts
}

rows <- list()
for (fn in files) {
  for (method in methods) {
    sub <- d[d$file == fn & is.finite(d$slope), , drop = FALSE]
    if (method == "WLS") sub <- sub[is.finite(sub$se) & sub$se > 0, , drop = FALSE]
    n <- nrow(sub)
    rec <- data.frame(file = fn, method = method, status = "NOT_ASSESSED", n = n,
                      psiMax = NA_real_, psiMin = NA_real_, kappa = NA_real_, zMIC = NA_real_,
                      sse = NA_real_, ci_psiMax_low = NA_real_, ci_psiMax_high = NA_real_,
                      ci_psiMin_low = NA_real_, ci_psiMin_high = NA_real_,
                      ci_kappa_low = NA_real_, ci_kappa_high = NA_real_,
                      ci_zMIC_low = NA_real_, ci_zMIC_high = NA_real_,
                      n_starts = 0L, n_starts_ok = 0L, profile_ok = FALSE, ci_ok = FALSE,
                      message = "", stringsAsFactors = FALSE)
    if (n < 5) {
      rec$message <- "fewer_than_5_groups"
      rows[[length(rows) + 1]] <- rec
      next
    }
    sub <- sub[order(sub$dose), , drop = FALSE]
    cvec <- sub$dose; yvec <- sub$slope
    w <- if (method == "OLS") rep(1, n) else 1 / sub$se^2
    starts <- make_starts(cvec, yvec)
    rec$n_starts <- length(starts)
    best <- NULL; best_sse <- Inf; msgs <- character(0); n_ok <- 0L
    for (st in starts) {
      fit <- tryCatch(
        nls(slope ~ f(dose, la, lb, lk, lm), data = sub, start = st, weights = w,
            algorithm = "port", lower = lo, upper = hi,
            control = nls.control(maxiter = 500, tol = 1e-12, warnOnly = TRUE)),
        error = function(e) { msgs <<- c(msgs, conditionMessage(e)); NULL })
      if (is.null(fit)) next
      cf <- coef(fit)
      if (any(!is.finite(cf))) next
      conv <- tryCatch(summary(fit)$conv$isConv, error = function(e) TRUE)
      if (!isTRUE(conv)) {
        msgs <<- c(msgs, paste0("nls: ", tryCatch(summary(fit)$conv$stopMessage, error = function(e) "not converged")))
        next
      }
      pred <- f(cvec, cf[["la"]], cf[["lb"]], cf[["lk"]], cf[["lm"]])
      sse <- sum(w * (yvec - pred)^2)
      if (!is.finite(sse)) next
      n_ok <- n_ok + 1L
      if (sse < best_sse) { best_sse <- sse; best <- fit }
    }
    rec$n_starts_ok <- n_ok
    if (is.null(best)) {
      rec$message <- paste(unique(msgs)[1:min(3, length(unique(msgs)))], collapse = " | ")
      rows[[length(rows) + 1]] <- rec
      next
    }
    cf <- coef(best)
    rec$status <- "OK"
    rec$psiMax <- exp(cf[["la"]]); rec$psiMin <- -exp(cf[["lb"]])
    rec$kappa <- exp(cf[["lk"]]); rec$zMIC <- exp(cf[["lm"]])
    rec$sse <- best_sse
    pr <- tryCatch(profile(best, alphamax = 0.01), error = function(e) { msgs <<- c(msgs, paste0("profile: ", conditionMessage(e))); NULL })
    if (!is.null(pr)) {
      rec$profile_ok <- TRUE
      ci <- tryCatch(confint(pr, level = 0.95), error = function(e) { msgs <<- c(msgs, paste0("confint: ", conditionMessage(e))); NULL })
      if (!is.null(ci)) {
        rec$ci_ok <- TRUE
        rec$ci_psiMax_low <- exp(ci["la", 1]); rec$ci_psiMax_high <- exp(ci["la", 2])
        rec$ci_psiMin_low <- -exp(ci["lb", 2]); rec$ci_psiMin_high <- -exp(ci["lb", 1])
        rec$ci_kappa_low <- exp(ci["lk", 1]); rec$ci_kappa_high <- exp(ci["lk", 2])
        rec$ci_zMIC_low <- exp(ci["lm", 1]); rec$ci_zMIC_high <- exp(ci["lm", 2])
      }
    }
    rec$message <- paste(unique(msgs)[1:min(3, length(unique(msgs)))], collapse = " | ")
    rows[[length(rows) + 1]] <- rec
  }
}
out <- do.call(rbind, rows)
write.csv(out, out_csv, row.names = FALSE)
cat("R", as.character(getRversion()), "nls rows:", nrow(out),
    "OK:", sum(out$status == "OK"), "profile_ok:", sum(out$profile_ok),
    "ci_ok:", sum(out$ci_ok), "\n")
