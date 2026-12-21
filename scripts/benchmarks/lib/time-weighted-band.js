/**
 * Time-weighted band weights, kept pure and separate from the evaluation script
 * so the pre-registered formula can be tested without running the study.
 *
 * w(t) = sqrt(max(d(t)/max d, ε) · max(r(t), ε))
 *
 * d(t) is the central difference of the mean curve, r(t) its rescaled height.
 * The weight reads the mean curve only — never a calibration score — which is
 * the condition under which the split-conformal exchangeability argument still
 * holds. A flat plateau sends d to zero, so ε is a floor rather than a
 * smoothing constant: without it w would collapse and the plateau would own the
 * max over t.
 */
export function weightsFor(meanCurve, epsilon) {
  if (!Array.isArray(meanCurve) || meanCurve.length < 2) {
    throw new RangeError("meanCurve must supply at least two points.");
  }
  if (!(epsilon > 0 && epsilon < 1)) throw new RangeError("epsilon must be in (0, 1).");
  const count = meanCurve.length;
  const slopes = new Array(count);
  for (let index = 0; index < count; index += 1) {
    const left = Math.max(0, index - 1);
    const right = Math.min(count - 1, index + 1);
    slopes[index] = Math.abs((meanCurve[right] - meanCurve[left]) / (right - left));
  }
  const maxSlope = Math.max(...slopes);
  const low = Math.min(...meanCurve);
  const high = Math.max(...meanCurve);
  const spread = high - low;
  const weights = new Array(count);
  for (let index = 0; index < count; index += 1) {
    const slopeTerm = maxSlope > 0 ? slopes[index] / maxSlope : 0;
    const heightTerm = spread > 0 ? (meanCurve[index] - low) / spread : 0;
    weights[index] = Math.sqrt(Math.max(slopeTerm, epsilon) * Math.max(heightTerm, epsilon));
  }
  return weights;
}
