# External parity check: limma::fitFDistRobustly / squeezeVar(robust=TRUE)
# Usage: Rscript research-audit/check_limma_robust.R <cases.json> <out.json>
args <- commandArgs(trailingOnly=TRUE)
lib <- Sys.getenv("ECOLAB_R_LIB", "")
if (nzchar(lib)) .libPaths(c(strsplit(lib, .Platform$path.sep)[[1]], .libPaths()))
suppressMessages(library(limma))
if (!requireNamespace("jsonlite", quietly=TRUE)) stop("jsonlite required")
library(jsonlite)
cases <- fromJSON(args[[1]], simplifyVector=FALSE)
out <- list()
for (nm in names(cases)) {
  x <- as.numeric(unlist(cases[[nm]]$x)); df <- as.numeric(unlist(cases[[nm]]$df))
  f <- fitFDistRobustly(x, df1=df)
  sv <- squeezeVar(x, df=df, robust=TRUE)
  out[[nm]] <- list(scale=f$scale, df2=ifelse(is.finite(f$df2), f$df2, "Inf"),
                    df2_shrunk=lapply(f$df2.shrunk, function(v) if (is.finite(v)) v else "Inf"),
                    prob_outlier=as.numeric(f$prob.outlier),
                    var_post=as.numeric(sv$var.post), var_prior=sv$var.prior)
}
write_json(out, args[[2]], digits=15, auto_unbox=TRUE, null="null")
cat("limma", as.character(packageVersion("limma")), "checked", length(out), "cases\n")
