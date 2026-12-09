import { createRandom } from "../../../src/analysis/random.js";

/** Standard normal draw from the project RNG (Box–Muller, open interval). */
export function gaussian(rng) {
  const u1 = rng.nextOpen();
  const u2 = rng.nextOpen();
  return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
}

/** Stationary AR(1) residuals with unit-free correlation phi and marginal sd sigma. */
export function ar1Residuals(rng, count, sigma, phi) {
  if (!(sigma > 0)) throw new RangeError("sigma must be positive.");
  if (!(phi >= 0 && phi < 1)) throw new RangeError("phi must be in [0, 1).");
  const residuals = new Array(count);
  let previous = gaussian(rng) * sigma;
  residuals[0] = previous;
  const innovation = sigma * Math.sqrt(1 - phi * phi);
  for (let index = 1; index < count; index += 1) {
    previous = phi * previous + innovation * gaussian(rng);
    residuals[index] = previous;
  }
  return residuals;
}

/** Wilson score interval for a binomial proportion. */
export function wilsonInterval(successes, total, z = 1.959963984540054) {
  if (!Number.isInteger(total) || total <= 0) throw new RangeError("total must be a positive integer.");
  if (!Number.isInteger(successes) || successes < 0 || successes > total) throw new RangeError("successes must be within [0, total].");
  const p = successes / total;
  const denominator = 1 + (z * z) / total;
  const centre = (p + (z * z) / (2 * total)) / denominator;
  const halfWidth = (z * Math.sqrt((p * (1 - p)) / total + (z * z) / (4 * total * total))) / denominator;
  return { lower: Math.max(0, centre - halfWidth), upper: Math.min(1, centre + halfWidth) };
}

/**
 * Smallest number of exchangeable calibration units whose conformal order statistic
 * can reach the requested level: need ceil((n + 1) * level) <= n.
 */
export function requiredCalibrationUnits(level) {
  if (!(level > 0 && level < 1)) throw new RangeError("level must be in (0, 1).");
  for (let units = 1; units <= 10_000; units += 1) {
    if (Math.ceil((units + 1) * level) <= units) return units;
  }
  return null;
}

/**
 * Smallest number of training trajectories whose calibration split still yields
 * `requiredCalibrationUnits(level)` calibration units. The split keeps
 * `max(1, ceil(trainingCount * fraction))` units, so this is not `required / fraction`:
 * at a 40% fraction, 8 training curves already give 4 calibration units.
 */
export function requiredTrainingCurves(level, calibrationFraction) {
  if (!(calibrationFraction > 0 && calibrationFraction < 1)) {
    throw new RangeError("calibrationFraction must be in (0, 1).");
  }
  const required = requiredCalibrationUnits(level);
  for (let training = 1; training <= 10_000; training += 1) {
    if (Math.max(1, Math.ceil(training * calibrationFraction)) >= required) return training;
  }
  return null;
}

/**
 * One-based index of the calibration order statistic split conformal selects for `level`
 * with `calibrationUnits` scores. The achievable marginal level is exactly
 * `oneBasedOrderStatistic / (calibrationUnits + 1)`, which is why a finite calibration set
 * can only resolve levels on that grid.
 */
export function conformalOrderStatistic(level, calibrationUnits) {
  if (!(level > 0 && level < 1)) throw new RangeError("level must be in (0, 1).");
  if (!Number.isInteger(calibrationUnits) || calibrationUnits <= 0) {
    throw new RangeError("calibrationUnits must be a positive integer.");
  }
  const oneBased = Math.ceil((calibrationUnits + 1) * level);
  if (oneBased > calibrationUnits) {
    throw new RangeError(`Level ${level} needs at least ${requiredCalibrationUnits(level)} calibration units; ${calibrationUnits} cannot resolve it.`);
  }
  return oneBased;
}

/**
 * Beta(a, b) mean and standard deviation, used as the exact reference for the distribution
 * of conditional coverage. For split conformal with iid continuous scores, the conditional
 * coverage of the q-th order statistic out of n calibration scores is Beta(q, n + 1 - q);
 * its mean q / (n + 1) is exactly the marginal guarantee.
 */
export function betaReference(alpha, beta) {
  if (!(alpha > 0) || !(beta > 0)) throw new RangeError("Beta parameters must be positive.");
  const total = alpha + beta;
  return {
    alpha, beta,
    mean: alpha / total,
    standardDeviation: Math.sqrt((alpha * beta) / (total * total * (total + 1))),
  };
}

/** Linear interpolation of a mean curve, clamped to the observed time support. */
function interpolateMean(meanCurve, timeHours) {
  const first = meanCurve[0];
  const last = meanCurve[meanCurve.length - 1];
  if (timeHours <= first.timeHours) return first.predicted;
  if (timeHours >= last.timeHours) return last.predicted;
  let index = 1;
  while (index < meanCurve.length && meanCurve[index].timeHours < timeHours) index += 1;
  const left = meanCurve[index - 1];
  const right = meanCurve[index];
  const weight = (timeHours - left.timeHours) / (right.timeHours - left.timeHours);
  return left.predicted + weight * (right.predicted - left.predicted);
}

/** Time of steepest rise, used as the pivot for a slope change. */
function inflectionTime(meanCurve) {
  let best = 1;
  let bestSlope = -1;
  for (let index = 1; index < meanCurve.length; index += 1) {
    const slope = Math.abs((meanCurve[index].predicted - meanCurve[index - 1].predicted)
      / (meanCurve[index].timeHours - meanCurve[index - 1].timeHours));
    if (slope > bestSlope) {
      bestSlope = slope;
      best = index;
    }
  }
  return meanCurve[best].timeHours;
}

/**
 * Residual vector for one simulated trajectory, relative to the mean curve.
 *
 * `offsetSigma` adds a per-trajectory constant shift (between-curve level differences).
 * `phi` adds within-trajectory AR(1) correlation.
 * `timeShiftSd` shifts the curve in time (a lag/inflection displacement).
 * `slopeSd` rescales time about the steepest point, which makes the rise steeper or
 * shallower while leaving the endpoints roughly in place.
 *
 * The two shape terms are geometric re-parameterisations of the observed mean curve, not
 * fitted batch-effect estimates; they quantify sensitivity to shape variation, not its size.
 * `futureScale` multiplies the future-side draws only, which lets a scenario deliberately
 * break the exchangeability the band relies on.
 */
function drawResiduals(rng, spec, futureScale = null) {
  const { count, sigma, phi, offsetSigma, meanCurve, slopeSd, timeShiftSd } = spec;
  const scale = futureScale ?? { offset: 1, slope: 1, timeShift: 1 };
  const offset = offsetSigma > 0 ? gaussian(rng) * offsetSigma * scale.offset : 0;
  const noise = phi > 0
    ? ar1Residuals(rng, count, sigma, phi)
    : Array.from({ length: count }, () => gaussian(rng) * sigma);
  const slopeAmplitude = slopeSd > 0 ? gaussian(rng) * slopeSd * scale.slope : 0;
  const shift = timeShiftSd > 0 ? gaussian(rng) * timeShiftSd * scale.timeShift : 0;
  if (!meanCurve || (slopeAmplitude === 0 && shift === 0)) {
    return noise.map((value) => offset + value);
  }
  const pivot = slopeAmplitude === 0 ? null : inflectionTime(meanCurve);
  return meanCurve.map((point, index) => {
    let warped = point.timeHours - shift;
    if (pivot !== null) warped = pivot + (warped - pivot) / (1 + slopeAmplitude);
    return interpolateMean(meanCurve, warped) - point.predicted + offset + noise[index];
  });
}

function maximumAbsolute(values) {
  let maximum = 0;
  for (const value of values) {
    const magnitude = Math.abs(value);
    if (magnitude > maximum) maximum = magnitude;
  }
  return maximum;
}

/** Nearest-rank quantile of an already sorted array. */
export function sortedQuantile(sorted, probability) {
  if (!Array.isArray(sorted) || sorted.length === 0) throw new RangeError("sorted must be a non-empty array.");
  if (!(probability >= 0 && probability <= 1)) throw new RangeError("probability must be in [0, 1].");
  return sorted[Math.min(sorted.length - 1, Math.max(0, Math.floor(probability * sorted.length)))];
}

function summarize(values) {
  const sorted = [...values].sort((left, right) => left - right);
  const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
  const variance = values.length > 1
    ? values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1)
    : 0;
  return {
    mean,
    standardDeviation: Math.sqrt(variance),
    minimum: sorted[0],
    maximum: sorted[sorted.length - 1],
    quantiles: Object.fromEntries([0.05, 0.25, 0.5, 0.75, 0.95]
      .map((probability) => [String(probability), sortedQuantile(sorted, probability)])),
  };
}

/**
 * Conditional coverage given one fixed radius: how often a future trajectory drawn from
 * the stated residual model is contained by a band of that exact width.
 *
 * The radius is held fixed here, so the returned coverage averages over future trajectories
 * only, given one realised radius. Its Wilson interval therefore describes future-trajectory
 * sampling noise alone and must not be read as an interval for the band's coverage. Use
 * `simulateCalibrationStudy` for the marginal guarantee.
 */
export function simulateCoverage({
  count,
  sigma,
  radius,
  replicates,
  seed,
  phi = 0,
  offsetSigma = 0,
}) {
  if (!Number.isInteger(count) || count <= 0) throw new RangeError("count must be a positive integer.");
  if (!(sigma > 0)) throw new RangeError("sigma must be positive.");
  if (!(radius >= 0)) throw new RangeError("radius must be non-negative.");
  if (!Number.isInteger(replicates) || replicates <= 0) throw new RangeError("replicates must be a positive integer.");
  if (!(offsetSigma >= 0)) throw new RangeError("offsetSigma must be non-negative.");
  const rng = createRandom(seed);
  const spec = { count, sigma, phi, offsetSigma, meanCurve: null, slopeSd: 0, timeShiftSd: 0 };
  let covered = 0;
  let pointCovered = 0;
  let pointCount = 0;
  let sumMaximum = 0;
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const residuals = drawResiduals(rng, spec);
    let maximum = 0;
    for (const residual of residuals) {
      const magnitude = Math.abs(residual);
      if (magnitude <= radius) pointCovered += 1;
      if (magnitude > maximum) maximum = magnitude;
    }
    pointCount += count;
    sumMaximum += maximum;
    if (maximum <= radius) covered += 1;
  }
  return {
    replicates,
    covered,
    coverage: covered / replicates,
    coverageInterval95: wilsonInterval(covered, replicates),
    intervalScope: "future_trajectories_only_given_one_realised_radius",
    meanMaximumAbsoluteResidual: sumMaximum / replicates,
    pointCoverage: pointCovered / pointCount,
  };
}

/**
 * Repeated-calibration study: every replicate draws a fresh calibration set, computes the
 * split-conformal radius from it, and then measures coverage on fresh future trajectories.
 *
 * Two quantities are reported separately because they answer different questions:
 *
 * - Marginal coverage averages over the calibration draw AND the future trajectory. This is
 *   the quantity split conformal actually guarantees, and the only one with a finite-sample
 *   lower bound. Because future trajectories sharing one calibration set are correlated, its
 *   standard error must be taken ACROSS calibration replicates; the pooled-pair Wilson
 *   interval is also returned but is labelled as ignoring calibration-set sampling.
 * - Conditional coverage fixes one realised radius. Under iid continuous scores it follows
 *   Beta(q, n + 1 - q) exactly, and it does not concentrate at the nominal level for any
 *   finite n. Its spread is what a single user of one fitted band experiences.
 *
 * `futureScale` multiplies the offset and shape draws for future trajectories only. At 1 the
 * calibration and future laws are exchangeable and marginal coverage must land on nominal;
 * above 1 exchangeability is deliberately violated to quantify sensitivity, which is not a
 * coverage guarantee.
 */
export function simulateCalibrationStudy({
  count,
  level,
  calibrationUnits,
  replicates,
  futureReplicates,
  seed,
  sigma,
  phi = 0,
  offsetSigma = 0,
  meanCurve = null,
  slopeSd = 0,
  timeShiftSd = 0,
  futureScale = null,
}) {
  if (!Number.isInteger(count) || count <= 0) throw new RangeError("count must be a positive integer.");
  if (!(sigma > 0)) throw new RangeError("sigma must be positive.");
  if (!Number.isInteger(replicates) || replicates < 2) throw new RangeError("replicates must be an integer of at least two.");
  if (!Number.isInteger(futureReplicates) || futureReplicates <= 0) throw new RangeError("futureReplicates must be a positive integer.");
  if (!(offsetSigma >= 0)) throw new RangeError("offsetSigma must be non-negative.");
  if (!(slopeSd >= 0)) throw new RangeError("slopeSd must be non-negative.");
  if (!(timeShiftSd >= 0)) throw new RangeError("timeShiftSd must be non-negative.");
  if (futureScale !== null) {
    if (typeof futureScale !== "object" || Array.isArray(futureScale)) throw new RangeError("futureScale must be an object.");
    for (const key of ["offset", "slope", "timeShift"]) {
      const value = futureScale[key] ?? 1;
      if (!(value >= 0)) throw new RangeError(`futureScale.${key} must be non-negative.`);
    }
  }
  const oneBasedOrderStatistic = conformalOrderStatistic(level, calibrationUnits);
  if (meanCurve !== null) {
    if (!Array.isArray(meanCurve) || meanCurve.length !== count) {
      throw new RangeError("meanCurve must supply one entry per prediction time point.");
    }
    if (!meanCurve.every((point) => Number.isFinite(point?.timeHours) && Number.isFinite(point?.predicted))) {
      throw new RangeError("meanCurve entries require finite timeHours and predicted values.");
    }
  }
  if (meanCurve === null && (slopeSd > 0 || timeShiftSd > 0)) {
    throw new RangeError("slopeSd and timeShiftSd require meanCurve; shape variation is defined against the fitted mean curve.");
  }
  const rng = createRandom(seed);
  const spec = { count, sigma, phi, offsetSigma, meanCurve, slopeSd, timeShiftSd };
  const scale = futureScale === null ? null : {
    offset: futureScale.offset ?? 1,
    slope: futureScale.slope ?? 1,
    timeShift: futureScale.timeShift ?? 1,
  };
  const conditionalCoverages = [];
  const radii = [];
  let marginalCovered = 0;
  let pointCovered = 0;
  let pointTotal = 0;
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const scores = new Array(calibrationUnits);
    for (let unit = 0; unit < calibrationUnits; unit += 1) scores[unit] = maximumAbsolute(drawResiduals(rng, spec));
    scores.sort((left, right) => left - right);
    const radius = scores[oneBasedOrderStatistic - 1];
    radii.push(radius);
    let covered = 0;
    for (let future = 0; future < futureReplicates; future += 1) {
      const residuals = drawResiduals(rng, spec, scale);
      if (maximumAbsolute(residuals) <= radius) covered += 1;
      for (const value of residuals) {
        if (Math.abs(value) <= radius) pointCovered += 1;
      }
      pointTotal += count;
    }
    marginalCovered += covered;
    conditionalCoverages.push(covered / futureReplicates);
  }
  const total = replicates * futureReplicates;
  const conditionalSummary = summarize(conditionalCoverages);
  // Two independent sources of Monte-Carlo noise must be reported separately. The
  // conditional coverage of one radius is estimated from `futureReplicates` futures;
  // the marginal coverage is estimated from `replicates * futureReplicates` futures,
  // though its inferential standard error is taken across calibration draws below.
  const pooledCoverage = marginalCovered / total;
  const pooledBinomialStandardError = Math.sqrt(pooledCoverage * (1 - pooledCoverage) / total);
  const pooledRelativeStandardError = pooledCoverage > 0
    ? pooledBinomialStandardError / pooledCoverage
    : null;
  const conditionalMonteCarloStandardError = Math.sqrt(
    conditionalSummary.mean * (1 - conditionalSummary.mean) / futureReplicates,
  );
  const conditionalMonteCarloRelativeStandardError = conditionalSummary.mean > 0
    ? conditionalMonteCarloStandardError / conditionalSummary.mean
    : null;
  const standardError = conditionalSummary.standardDeviation / Math.sqrt(replicates);
  const z = 1.959963984540054;
  const naive = wilsonInterval(marginalCovered, total);
  const naiveStandardError = (naive.upper - naive.lower) / (2 * z);
  const threshold = Math.max(0, level - 0.05);
  const reference = betaReference(oneBasedOrderStatistic, calibrationUnits + 1 - oneBasedOrderStatistic);
  return {
    level,
    calibrationUnits,
    oneBasedOrderStatistic,
    achievedMarginalLevel: oneBasedOrderStatistic / (calibrationUnits + 1),
    exactTargetNote:
      "The exact marginal target is k / (n + 1), where k is the one-based order statistic and n the "
      + "calibration-unit count. It is a finite-sample grid, not an approximation: n=4 gives 4/5 = 0.800; "
      + "with n=20 the 90% level resolves to 19/21 and the 95% level to 20/21.",
    levelGridExamples: [
      { calibrationUnits: 4, level: 0.8, orderStatistic: 4, exactTarget: 4 / 5 },
      { calibrationUnits: 20, level: 0.9, orderStatistic: 19, exactTarget: 19 / 21 },
      { calibrationUnits: 20, level: 0.95, orderStatistic: 20, exactTarget: 20 / 21 },
    ],
    replicates,
    futureReplicates,
    marginal: {
      covered: marginalCovered,
      total,
      coverage: marginalCovered / total,
      standardError,
      interval95: {
        lower: Math.max(0, conditionalSummary.mean - z * standardError),
        upper: Math.min(1, conditionalSummary.mean + z * standardError),
      },
      intervalScope: "calibration_draws_and_future_trajectories",
      monteCarloStandardError: pooledBinomialStandardError,
      monteCarloRelativeStandardError: pooledRelativeStandardError,
      monteCarloNote:
        "Binomial standard error from the finite number of simulated future trajectories, divided by the " +
        "coverage for the relative figure. It is NOT the inferential standard error of the band.",
      futureOnlyInterval95: naive,
      futureOnlyStandardError: naiveStandardError,
      standardErrorRatio: naiveStandardError > 0 ? standardError / naiveStandardError : null,
      note: "The interval above is cluster-robust: its standard error is taken across calibration draws. futureOnlyInterval95 treats every (calibration, future) pair as independent and is reported only to show how much narrower it is.",
    },
    conditional: {
      ...conditionalSummary,
      threshold,
      probabilityAtOrBelowThreshold: conditionalCoverages.filter((value) => value <= threshold).length / conditionalCoverages.length,
      intervalScope: "one_realised_radius_future_trajectories_only",
      monteCarloStandardError: conditionalMonteCarloStandardError,
      monteCarloRelativeStandardError: conditionalMonteCarloRelativeStandardError,
      monteCarloNote:
        "Standard error of one replicate's conditional-coverage estimate from a finite future sample, " +
        "and that error divided by the estimate. It is distinct from the Beta(q, n+1-q) spread across radii.",
    },
    radius: summarize(radii),
    pointCoverage: pointTotal > 0 ? pointCovered / pointTotal : null,
    betaReference: {
      ...reference,
      note: "Exact reference distribution of conditional coverage for iid continuous scores: Beta(q, n + 1 - q), with q the one-based calibration order statistic.",
    },
  };
}

/** Sample standard deviation (n − 1); returns null for fewer than two finite values. */
export function sampleStandardDeviation(values) {
  const finite = values.filter(Number.isFinite);
  if (finite.length < 2) return null;
  const mean = finite.reduce((sum, value) => sum + value, 0) / finite.length;
  const variance = finite.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (finite.length - 1);
  return Math.sqrt(variance);
}
