# R reference pipeline for the Foerster et al. (2016) time-kill data (R06).
#
# Reproduces the paper's stage one (censReg censored regression on log CFU over
# 0-6 h, left = log(100); OLS when a concentration has no censored observation)
# and stage two (drc::drm LL.4 on the estimated growth rates), for the 23 raw
# files vendored in validation/datasets/foerster-2016-timekill-v1/raw.
#
# Usage:
#   Rscript research-audit/check_foerster_censreg.R <dataset_dir> <out_dir>
# Writes <out_dir>/foerster_stage1_slopes_r.csv and <out_dir>/foerster_drc_r.csv.
suppressMessages({library(censReg); library(drc)})

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 2) stop("usage: check_foerster_censreg.R <dataset_dir> <out_dir>")
dataset_dir <- args[1]; out_dir <- args[2]
raw_dir <- file.path(dataset_dir, "raw")
dir.create(out_dir, showWarnings = FALSE, recursive = TRUE)

files <- list.files(raw_dir, pattern = "\\.txt$")
files <- files[!grepl("samplenames", files)]
slope_rows <- list(); par_rows <- list()

for (fn in files) {
  data <- read.table(file.path(raw_dir, fn), header = TRUE)
  data$count[data$hours == 0] <- exp(mean(log(data$count[data$hours == 0])))
  data$dilution[data$hours == 0] <- exp(mean(log(data$dilution[data$hours == 0])))
  hours <- data$hours
  cfu <- data$count * data$dilution * 100
  cfu[cfu == 0] <- 100
  dose_all <- data$antibiotic.conc
  for (dose in sort(unique(dose_all))) {
    sel <- hours >= 0 & hours <= 6 & dose_all == dose
    cens <- as.numeric(cfu[sel] <= 100)
    y <- log(cfu[sel]); x <- hours[sel]
    if (sum(cens) == 0) {
      fit <- lm(y ~ x); sl <- coef(fit)[2]; se <- summary(fit)$coefficients[2, 2]; meth <- "ols"
    } else {
      fit <- try(censReg(y ~ x, left = log(100), data = data.frame(y = y, x = x)), silent = TRUE)
      if (inherits(fit, "try-error")) {
        sl <- NA; se <- NA; meth <- "failed"
      } else {
        sl <- coef(fit)[2]
        se <- tryCatch(summary(fit)$estimate[2, 2], error = function(e) NA)
        meth <- "censReg"
      }
    }
    slope_rows[[length(slope_rows) + 1]] <- data.frame(
      file = fn, dose = dose, n = sum(sel), n_censored = sum(cens),
      slope = as.numeric(sl), se = as.numeric(se), method = meth)
  }
}
slopes <- do.call(rbind, slope_rows)
write.csv(slopes, file.path(out_dir, "foerster_stage1_slopes_r.csv"), row.names = FALSE)

for (fn in files) {
  d <- slopes[slopes$file == fn & is.finite(slopes$slope), ]
  m <- try(drm(slope ~ dose, data = d, fct = LL.4()), silent = TRUE)
  if (inherits(m, "try-error")) {
    par_rows[[length(par_rows) + 1]] <- data.frame(file = fn, ok = FALSE)
    next
  }
  cf <- coef(m); se <- summary(m)$coefficients[, 2]
  zmic <- tryCatch(ED(m, type = "absolute", interval = "none", method = "grid", respLev = 0)[1, 1], error = function(e) NA)
  zse <- tryCatch(ED(m, type = "absolute", interval = "none", method = "grid", respLev = 0)[1, 2], error = function(e) NA)
  par_rows[[length(par_rows) + 1]] <- data.frame(
    file = fn, ok = TRUE, kappa = cf[1], psiMax = cf[3], psiMin = cf[2], zMIC = zmic,
    kappaSe = se[1], psiMaxSe = se[3], psiMinSe = se[2], zMICSe = zse, n_conc = nrow(d))
}
pars <- do.call(rbind, par_rows)
write.csv(pars, file.path(out_dir, "foerster_drc_r.csv"), row.names = FALSE)
cat("slopes:", nrow(slopes), "rows,", sum(slopes$method == "failed"), "failed;",
    "drc:", nrow(pars), "fits\n")
