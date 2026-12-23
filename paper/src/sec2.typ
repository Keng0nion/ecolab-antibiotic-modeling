= Mathematical foundations

== Bacterial growth models

EcoLab has three levels of growth models: a logistic mechanistic model, an OD600 observation layer, and empirical Logistic and Gompertz curves fitted to OD. In the mechanistic model, population density $N$ (CFU/mL) follows, when the net growth rate $psi$ (log10 units per hour) is positive,

$ (dif N) / (dif t) = ln(10) thin psi thin N (1 - N \/ K), $

with carrying capacity $K$. With $n = log_10 N$, $n_0 = log_10 N_0$ and $k = log_10 K$, the segment starting at $t_0$ has the closed-form solution

$ n(t) = k - log_10(1 + (10^(k - n_0) - 1) thin 10^(-psi (t - t_0))). $

The solution is exponential far below $K$ and plateaus near $K$. OD600 is linked to density by $"OD"_(600)(t) = b + s dot N(t) \/ K$, with baseline $b$ and saturated turbidity $s$; the OD model has four free mean parameters ($psi_max$, $log_10 N_0$, $b$, $s$), and the independent validation uses 352 observations with 348 residual degrees of freedom. Empirical curves are Logistic, $"OD"(t) = b + A \/ (1 + exp(-r(t - t_i)))$, and Gompertz, $"OD"(t) = b + A exp(-exp(-r(t - t_i)))$, with amplitude $A$, shape $r$ (1/h) and inflection time $t_i$; $r$ is a shape coefficient, not a growth rate, and $t_i$ is not a physiological lag.

== Antibiotic pharmacodynamic models

Let $C$ be drug concentration (mg/L). The four-parameter function of Regoes et al. [1, 23] is

$ psi(C) = psi_max - (psi_max - psi_min) dot frac((C \/ z_"MIC")^kappa, (C \/ z_"MIC")^kappa - psi_min \/ psi_max), quad C > 0, $

with $psi(0) = psi_max$. Direct evaluation overflows at extreme $C \/ z_"MIC"$, so the software uses the equivalent logistic form

$ q(C) = 1 / (1 + exp(-x)), quad x = kappa ln(C \/ z_"MIC") - ln(-psi_min \/ psi_max), quad psi(C) = psi_max (1 - q) + psi_min q, $

with $q = 0$ at $C = 0$. Three properties follow: $psi(0) = psi_max$, $psi(z_"MIC") = 0$, and $psi -> psi_min$ at high concentration. Differentiation gives

$ (dif psi) / (dif ln C) = -kappa (psi_max - psi_min) q (1 - q) < 0, $

so $psi$ is strictly decreasing in concentration and $z_"MIC"$ is the unique zero-growth concentration. At fixed concentration, population density follows

$ (dif N) / (dif t) = ln(10) thin psi(C) thin N (1 - N \/ K), quad psi(C) > 0; quad (dif log_10 N) / (dif t) = psi(C), quad psi(C) <= 0, $

and both segments have closed forms:

$ n(t) = k - log_10(1 + (10^(k - n_0) - 1) thin 10^(-psi(C) (t - t_0))), quad psi(C) > 0; quad n(t) = n_0 + psi(C) (t - t_0), quad psi(C) <= 0. $

For a changing concentration the regimen is discretised into constant-concentration segments advanced with continuous state; the analytic solution differs from DOP853 by at most $1.51 times 10^(-12)$ log10. The box in log-parameter space is $psi_max in [0.001, 5]$, $psi_min in [-20, -0.001]$, $kappa in [0.1, 8]$ and $z_"MIC" in [10^(-4), 100]$; an optimum within $10^(-5)$ of a bound in log space carries a `box_constrained` flag.

== Parameter estimation

Groups $i = 1, ..., G$ at fixed concentration $C_i$ have $m_i$ observations $y_(i j) = log_10 ("CFU"\/"mL")$. Stage one regresses each group on time:

$ b_i = (sum_j (t_(i j) - overline(t)_i)(y_(i j) - overline(y)_i)) / (S_(x x, i)), quad v_i = ("SSE"_i) / ((m_i - 2) S_(x x, i)), quad nu_i = m_i - 2. $

With left-censoring, stage one switches to Tobit censored normal regression [11]: an observation below the detection limit $L$ contributes $ln Phi((L - mu_i) \/ sigma_i)$. If only the baseline is uncensored the slope likelihood is monotone, the engine returns `unbounded`, and an all-censored group raises an actionable error unless it is dropped. Stage two treats $(C_i, b_i)$ as observations and minimises

$ hat(theta) = arg min_(theta in Theta) sum_(i=1)^G w_i (b_i - psi(C_i; theta))^2. $

Weights define five methods. `OLS` uses $w_i = 1$; `WLS` uses $w_i = 1 \/ sqrt(v_i)$; `fixed` shrinks each variance halfway to the mean with $w_i = 1 \/ sqrt(tilde(v)_i)$; `adaptive` estimates the shrinkage by moments,

$ lambda = "clip"((1 - 1\/G) (sum_i 2 v_i^2 \/ (nu_i + 2)) / (sum_i (v_i - overline(v))^2), 0, 1), quad tilde(v)_i = (1 - lambda) v_i + lambda overline(v). $

`adaptive-eb` assumes $s_i^2 tilde s_0^2 F_(nu_i, d_0)$, estimates the prior scale and degrees of freedom from winsorised moments of $ln s_i^2$ [9], and sets

$ s_(i, "post")^2 = (nu_i s_i^2 + d_(0 i) s_0^2) / (nu_i + d_(0 i)), quad v_i^* = s_(i, "post")^2 \/ S_(x x, i) $

with $w_i = 1 \/ sqrt(v_i^*)$. The robust extension [10, 21] computes per-group prior degrees of freedom and outlier probabilities with 128-node Gauss-Legendre quadrature and is used only when some group has outlier probability at least 0.5; otherwise the fit reduces to the non-robust prior. The control `WLS_known` uses true weights. Stage two uses bounded trust-region least squares [18] with an analytic Jacobian and up to 26 starts: one box centre, 15 scrambled Sobol points, two uniform draws and up to eight variable-projection starts [34] (a 5 by 7 by 7 grid, deduplicated at log-parameter distance above 0.15). The engine reports KKT residual, Jacobian rank, condition number and correlations.

== Model evaluation and statistical inference

With independent Gaussian errors and unknown variance, $Delta "NLL" = n\/2 ln("SSE"_"constrained" \/ "SSE"_"unconstrained")$. For $p$ parameters and $n - p$ residual degrees of freedom, the finite-sample F reference maps the 95% quantile to the same scale:

$ c_F = n/2 ln(1 + F_(1, n-p)(0.95) \/ (n - p)), quad Delta "NLL" <= c_F. $

For the two-stage design ($n = 21$, $p = 4$), $n - p = 17$ and $c_F = 2.4420157$; for the OD validation ($n = 352$), $c_F = 1.9456$. On the $2 Delta "NLL"$ scale used by the OD module these are 4.8840 and 3.8912. The asymptotic reference is $1\/2 chi_1^2 (0.95) = 1.92073$ on the $Delta "NLL"$ scale (3.84146 on the $2 Delta "NLL"$ scale). The F reference is exact for linear Gaussian models with fixed weights and approximate for nonlinear regression with estimated weights; it is the default, and the asymptotic threshold is reported for comparison.

`profile_intervals` [19] follows the connected component from the estimate to $Delta "NLL" = c_F$ and refines with Brent's method; a boundary hit is marked `BOUNDARY_TRUNCATED`. `robust_profile_intervals` uses the leverage-corrected modified Hartung-Knapp factor [12, 13, 29]

$ q_("HK") = (sum_i e_i^2 \/ (1 - h_(i i))) / (sum_i e_i^2), quad c_("mHK") = n/2 ln(1 + max(1, q_("HK")) F_(1, n-4)(0.95) \/ (n - 4)), $

where $e_i = w_i (y_i - psi(C_i; hat(theta)))$ and $h_(i i)$ are leverages; the factor sits inside the logarithm. HC3 factors [14, 28, 40, 44] are diagnostics, and Scheffé and Bonferroni intervals [17, 39] give joint inference. Diagnostics include $R^2$, AIC, AICc and BIC from the Gaussian profile likelihood with $sum ln v_i$ and $k = p + 1$, pure-error lack of fit, leave-one-group-out influence [31], Cochran's $Q$ and $I^2$ [32], DerSimonian-Laird and REML $tau^2$ [15, 22, 38] with denominator $sum a_i (1 - h_(i i))$, Kish effective sample size, the Spearman variance trend [33], lag-1 autocorrelation and Durbin-Watson [30], curvature and repeated minima. Optimisation is checked on at most 11 fixed values per parameter (nine grid points, the current optimum and the truth); a better constrained point triggers up to three restarts. `GRID_CONSISTENT` means only that no better constrained solution was found on the scanned grid.
