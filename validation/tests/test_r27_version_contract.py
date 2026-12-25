"""R27 version-contract regression tests for the Python validation program.

Pins the validation program version, the version recorded by run_validation,
the local research server health version, and the analysis-run schema contract
for analysis 2.2.0. The application version derives from package.json so a
deliberate 6.2.2 upgrade keeps the health-version consistency check valid.
Only new tests live here; no existing test is modified.
"""
from __future__ import annotations

import json
import re
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import validation
from validation.local_research_server import Handler

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
APPLICATION_VERSION = PACKAGE["version"]
ANALYSIS_VERSION = "2.2.0"
# Pinned to the validation program version on main after merging R10/R19;
# update again after R14-R17 merge (expected 1.12.0).
VALIDATION_VERSION = "1.8.0"
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def test_validation_program_version_is_pinned():
    assert validation.__version__ == VALIDATION_VERSION
    assert SEMVER.fullmatch(validation.__version__)
    assert validation.__all__ == ["__version__"]
    source = (ROOT / "validation" / "__init__.py").read_text(encoding="utf-8")
    assert f'__version__ = "{VALIDATION_VERSION}"' in source


def test_run_validation_environment_and_summary_report_program_version():
    from validation import run_validation

    source = (ROOT / "validation" / "run_validation.py").read_text(encoding="utf-8")
    assert "from validation import __version__ as VALIDATION_VERSION" in source
    assert '"validationVersion": VALIDATION_VERSION' in source

    environment = run_validation._environment()
    assert environment["validationVersion"] == validation.__version__ == VALIDATION_VERSION
    for key in ("python", "numpy", "scipy", "platform", "generatedAt"):
        assert isinstance(environment[key], str) and environment[key]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00", environment["generatedAt"])
    summary = run_validation.build_summary_markdown({}, environment)
    assert f"验证程序版本：`{VALIDATION_VERSION}`" in summary


def test_local_research_server_health_version_matches_package():
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    assert package["version"] == APPLICATION_VERSION

    class QuietHandler(Handler):
        def log_message(self, format, *args):  # noqa: A002
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_port
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/two-stage/health",
            headers={"Host": f"127.0.0.1:{port}"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            assert response.status == 200
            payload = json.loads(response.read().decode("utf-8"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    assert payload == {"version": APPLICATION_VERSION, "local": True}
    http_check = (ROOT / "validation" / "research_replication" / "http_check.py").read_text(encoding="utf-8")
    assert f'"version":"{APPLICATION_VERSION}"' in http_check


def test_analysis_run_schema_accepts_current_analysis_contract():
    schema = json.loads((ROOT / "schemas" / "analysis-run.schema.json").read_text(encoding="utf-8"))
    assert schema["properties"]["schemaVersion"] == {"const": "1.0.0"}
    versions = schema["properties"]["versions"]
    assert versions["required"] == [
        "application",
        "core",
        "analysis",
        "analysisEngineId",
        "analysisImplementationId",
    ]
    assert versions["properties"]["analysis"]["enum"] == ["1.0.0", "2.0.0", "2.1.0", "2.2.0"]
    assert versions["properties"]["analysisEngineId"] == {"const": "ecolab.stage4.analysis"}
    assert versions["properties"]["analysisImplementationId"]["enum"] == [
        "ecolab-stage4-analysis-v1",
        "ecolab-research-analysis-v2",
    ]
    current = [
        entry for entry in versions["oneOf"]
        if entry["properties"]["analysis"] == {"const": ANALYSIS_VERSION}
    ]
    assert current == [{
        "properties": {
            "analysis": {"const": ANALYSIS_VERSION},
            "analysisImplementationId": {"const": "ecolab-research-analysis-v2"},
        },
    }]


def test_validation_model_registry_constants_match_registries():
    from validation.models import registry

    assert registry.DEFAULT_MODEL_ID == "ecolab.single-population.regoes-logistic"
    assert registry.DEFAULT_MODEL_VERSION == "1.0.0"
    assert registry.DEFAULT_PARAMETER_SET_ID == "ecolab.bw25113-m9-regoes-transferred"
    assert registry.DEFAULT_PARAMETER_SET_VERSION == "1.0.0"
    models = json.loads((ROOT / "data" / "registry" / "model-definitions.json").read_text(encoding="utf-8"))
    model = next(record for record in models["records"] if record["id"] == registry.DEFAULT_MODEL_ID)
    assert model["version"] == registry.DEFAULT_MODEL_VERSION
    assert model["implementationId"] == "regoes-logistic-piecewise-analytic-v1"
    parameter_sets = json.loads((ROOT / "data" / "registry" / "parameter-sets.json").read_text(encoding="utf-8"))
    parameter_set = next(record for record in parameter_sets["records"] if record["id"] == registry.DEFAULT_PARAMETER_SET_ID)
    assert parameter_set["version"] == registry.DEFAULT_PARAMETER_SET_VERSION
    assert parameter_set["modelRef"] == {
        "id": registry.DEFAULT_MODEL_ID,
        "version": registry.DEFAULT_MODEL_VERSION,
    }


def test_validation_results_manifest_is_frozen_historical_baseline():
    from validation import run_validation

    manifest = json.loads((ROOT / "validation" / "results" / "run_manifest.json").read_text(encoding="utf-8"))
    environment = manifest["environment"]
    assert environment["validationVersion"] == "1.0.0"
    assert SEMVER.fullmatch(environment["validationVersion"])
    assert environment["gitCommit"] == "ca1708d"
    assert environment["generatedAt"] == "2026-12-03T06:34:01+00:00"
    assert manifest["stages"] == list(run_validation.STAGES)
    for key in ("python", "numpy", "scipy", "platform", "gitCommit", "generatedAt"):
        assert key in environment
