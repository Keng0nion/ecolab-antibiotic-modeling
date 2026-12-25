import test from "node:test";
import assert from "node:assert/strict";
import {
  alignedValidationRows,
  renderResearchCharts,
  serializeResearchDashboard,
} from "../research/charts.js";
import {
  createNormalizedDataset,
  createResearchResult,
  createResearchV2Result,
} from "./research-test-fixtures.js";

test("alignedValidationRows tolerates missing inputs and prediction shapes", () => {
  assert.deepEqual(alignedValidationRows(null, null), []);
  assert.deepEqual(alignedValidationRows({ observations: [] }, {}), []);

  const dataset = {
    observations: [
      { observationId: "v1", independentUnitId: "u1", role: "validation", timeHours: 1, value: 0.1 },
      { observationId: "v2", independentUnitId: "u1", role: "validation", timeHours: 2, value: 0.2 },
      { observationId: "v3", independentUnitId: "u1", role: "validation", timeHours: 3, value: 0.3 },
    ],
  };
  const rows = alignedValidationRows(dataset, {
    validation: {
      predictions: [{ predicted: 0.11 }, { value: 0.22 }, 0.33],
      residuals: [{ residual: -0.01 }, { residual: -0.02 }, 0.03],
    },
  });
  assert.deepEqual(rows.map(({ prediction, residual }) => [prediction, residual]), [
    [0.11, -0.01],
    [0.22, -0.02],
    [0.33, undefined],
  ]);
});

test("renderResearchCharts handles missing containers and empty data", () => {
  assert.doesNotThrow(() => renderResearchCharts(null, {}));

  const container = { innerHTML: "" };
  renderResearchCharts(container, {
    dataset: { observations: [] },
    result: {},
    selectedValidationUnit: "missing-unit",
    locale: "en",
  });
  assert.equal((container.innerHTML.match(/<figure/g) ?? []).length, 5);
  assert.match(container.innerHTML, /No plottable data/);
  assert.doesNotMatch(container.innerHTML, /NaN/);

  const zhContainer = { innerHTML: "" };
  renderResearchCharts(zhContainer, {
    dataset: createNormalizedDataset(),
    result: createResearchResult(),
    selectedValidationUnit: "validation-unit",
    locale: "zh-CN",
  });
  assert.match(zhContainer.innerHTML, /锁定留出单元/);
  assert.match(zhContainer.innerHTML, /二维参数扫描/);
  assert.match(zhContainer.innerHTML, /10 小时不确定性区间/);
  assert.match(zhContainer.innerHTML, /10 小时敏感性/);
  assert.doesNotMatch(zhContainer.innerHTML, /NaN/);

  const development = createResearchV2Result();
  const devContainer = { innerHTML: "" };
  renderResearchCharts(devContainer, {
    dataset: createNormalizedDataset(),
    result: development,
    selectedValidationUnit: "validation-unit",
    locale: "zh-CN",
  });
  assert.match(devContainer.innerHTML, /开发单元/);
  assert.match(devContainer.innerHTML, /开发残差/);
});

test("chart figures cover scan, uncertainty and sensitivity edge cases", () => {
  const base = createResearchResult();
  const container = { innerHTML: "" };
  renderResearchCharts(container, {
    dataset: createNormalizedDataset(),
    result: {
      ...base,
      analyses: {
        ...base.analyses,
        parameterScan: {
          results: [
            { status: "failed", value: 1 },
            { status: "ok", value: Number.NaN },
          ],
        },
        monteCarlo: {
          summaries: {
            psiMaxLog10PerHour: { quantiles: { "0.025": 0.1, "0.5": 0.2, "0.975": 0.3 } },
          },
        },
        scalarOutput: { name: "psiMaxLog10PerHour" },
        sensitivity: {
          local: { byParameter: { a: { outputs: { psiMaxLog10PerHour: { derivative: 1 } } } } },
          morris: { byParameter: { a: { outputs: { psiMaxLog10PerHour: { muStar: 2 } } } } },
          sobolJansen: {
            byParameter: {
              a: {
                outputs: {
                  psiMaxLog10PerHour: {
                    firstOrder: 0.5,
                    totalOrder: 0.7,
                    firstOrderInterval: [0.4, 0.6],
                    totalOrderInterval: [0.6, 0.8],
                    precision: { assessed: 1, imprecise: 0, validReplicates: 10, invalidReplicates: 0, issues: ["ISSUE"] },
                  },
                },
              },
            },
            bootstrap: { confidenceLevel: 0.95, replicates: 40 },
          },
        },
      },
    },
    selectedValidationUnit: "validation-unit",
    locale: "en",
  });
  assert.match(container.innerHTML, /parameter-scan-empty/);
  assert.match(container.innerHTML, /Uncertainty interval at 10 h/);
  assert.match(container.innerHTML, /95% paired-row bootstrap intervals · 40 replicates/);
  assert.match(container.innerHTML, /ISSUE/);
  assert.match(container.innerHTML, /Morris: historical output scale/);
  assert.doesNotMatch(container.innerHTML, /NaN/);

  const numericQuantiles = { innerHTML: "" };
  renderResearchCharts(numericQuantiles, {
    dataset: createNormalizedDataset(),
    result: {
      ...base,
      analyses: {
        ...base.analyses,
        scalarOutput: { name: "psiMaxLog10PerHour" },
        monteCarlo: {
          summaries: {
            psiMaxLog10PerHour: { quantiles: { 0.025: 0.1, 0.5: 0.2, 0.975: 0.3 } },
          },
        },
        sensitivity: {
          local: { byParameter: { a: { outputs: { psiMaxLog10PerHour: { derivative: 1 } } } } },
          morris: { byParameter: {}, effectScale: "custom-scale" },
          sobolJansen: { byParameter: {} },
        },
      },
    },
    selectedValidationUnit: "validation-unit",
  });
  assert.match(numericQuantiles.innerHTML, /Uncertainty interval at 10 h/);
  assert.match(numericQuantiles.innerHTML, /custom-scale/);

  const partialQuantiles = { innerHTML: "" };
  renderResearchCharts(partialQuantiles, {
    dataset: createNormalizedDataset(),
    result: {
      ...base,
      analyses: {
        ...base.analyses,
        scalarOutput: { name: "psiMaxLog10PerHour" },
        monteCarlo: { summaries: { psiMaxLog10PerHour: { quantiles: { "0.025": 0.1 } } } },
      },
    },
    selectedValidationUnit: "validation-unit",
  });
  assert.match(partialQuantiles.innerHTML, /uncertainty-10h-empty/);

  const noPrecision = { innerHTML: "" };
  renderResearchCharts(noPrecision, {
    dataset: createNormalizedDataset(),
    result: {
      ...base,
      analyses: {
        ...base.analyses,
        sensitivity: {
          local: { byParameter: { a: { outputs: { psiMaxLog10PerHour: { derivative: 1 } } } } },
          morris: { byParameter: {} },
          sobolJansen: { byParameter: {} },
        },
      },
    },
    selectedValidationUnit: "validation-unit",
  });
  assert.match(noPrecision.innerHTML, /Precision: —/);
});

test("serializeResearchDashboard validates inputs and covers locales and defaults", () => {
  assert.throws(() => serializeResearchDashboard({ dataset: null, result: null }), /completed Research result and dataset/);
  assert.throws(() => serializeResearchDashboard({ dataset: createNormalizedDataset(), result: null }), /completed Research result and dataset/);

  const minimal = serializeResearchDashboard({
    dataset: { observations: [] },
    result: {},
    selectedValidationUnit: "missing-unit",
    locale: "en",
  });
  assert.match(minimal, /Run research-run · capability —/);
  assert.match(minimal, /height="1360"/);
  assert.match(minimal, /Dedicated dashboard for run research-run/);

  const zh = serializeResearchDashboard({
    dataset: createNormalizedDataset(),
    result: createResearchV2Result(),
    selectedValidationUnit: "validation-unit",
    locale: "zh-CN",
  });
  assert.match(zh, /Ecolab 研究仪表板/);
  assert.match(zh, /包含开发单元叠加图/);
  assert.match(zh, /来源 DOI/);

  const withRun = serializeResearchDashboard({
    dataset: createNormalizedDataset(),
    result: {
      ...createResearchResult(),
      capability: { level: "L2" },
      reproducibility: { runId: "run-123" },
    },
    selectedValidationUnit: "validation-unit",
    locale: "en",
  });
  assert.match(withRun, /Run run-123 · capability L2/);
  assert.match(withRun, /including held-out overlay/);
});
