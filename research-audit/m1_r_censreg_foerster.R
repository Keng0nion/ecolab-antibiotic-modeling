# M1 external-tool comparison: R censReg 0.5-40 stage-one Tobit slopes on Foerster data.
# Same input and preprocessing as research-audit/check_foerster_censreg.R:
#   raw/*.txt, hour-0 count/dilution replaced by geometric means, CFU = count*dilution*100,
#   zero counts set to 100 CFU/mL, window 0-6 h, left censoring at log(100),
#   OLS when no observation is censored, censReg otherwise.
# Usage: Rscript m1_r_censreg_foerster.R <dataset_dir> <out.csv> [Rlib]
args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 2) stop("usage: m1_r_censreg_foerster.R <dataset_dir> <out.csv> [Rlib]")
dataset_dir <- args[[1]]; out_csv <- args[[2]]
if (length(args) >= 3) .libPaths(c(args[[3]], .libPaths()))
suppressMessages(library(censReg))
raw_dir <- file.path(dataset_dir, "raw")
files <- list.files(raw_dir, pattern = "\\.txt$")
files <- files[!grepl("samplenames", files)]
rows <- list()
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
    rows[[length(rows) + 1]] <- data.frame(
      file = fn, dose = dose, n = sum(sel), n_censored = sum(cens),
      slope = as.numeric(sl), se = as.numeric(se), method = meth)
  }
}
out <- do.call(rbind, rows)
write.csv(out, out_csv, row.names = FALSE)
cat("R", as.character(getRversion()), "censReg", as.character(packageVersion("censReg")),
    "rows:", nrow(out), "ols:", sum(out$method == "ols"),
    "censReg:", sum(out$method == "censReg"), "failed:", sum(out$method == "failed"), "\n")
