"""R24 tests for validation/tools modules."""
import csv
import hashlib
import json
import math
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from validation.tools import (
    build_cond00003_replicates as b3,
    build_cond00007_cross_round as b7,
    build_foerster_dataset as bf,
    reproduce as rep,
    rng as trng,
    xlsx_table as xt,
)


class _FakeSheet:
    def __init__(self, rows):
        self._rows = rows

    def iter_rows(self, min_row=1, values_only=True):
        for row in self._rows[min_row - 1:]:
            yield row


class _FakeWorkbook:
    def __init__(self, sheets):
        self.sheetnames = list(sheets)
        self._sheets = sheets
        self.closed = False

    def __getitem__(self, name):
        return self._sheets[name]

    def close(self):
        self.closed = True


def test_rng_module(monkeypatch):
    assert trng._rotl(1, 1) == 2
    state, value = trng.splitmix32(0)
    assert state == 0x9E3779B9 and 0 <= value <= trng.MASK32
    with pytest.raises(ValueError, match="unsigned 32-bit"):
        trng._seed_state(-1)
    with pytest.raises(ValueError, match="unsigned 32-bit"):
        trng._seed_state(1 << 32)
    monkeypatch.setattr(trng, "splitmix32", lambda s: (s, 0))
    assert trng._seed_state(0) == [1, 0, 0, 0]
    monkeypatch.undo()
    g = trng.Xoshiro128SS(123)
    assert g.seed == 123 and g.algorithm == trng.RNG_ALGORITHM
    assert all(0 <= g.next_uint32() <= trng.MASK32 for _ in range(4))
    assert 0.0 <= g.random() < 1.0
    assert 0.0 < g.next_open() < 1.0
    assert g.randint(5, 5) == 5
    with pytest.raises(ValueError, match="high must be"):
        g.randint(5, 4)
    items = list(range(10))
    g.shuffle(items)
    assert sorted(items) == list(range(10))
    assert len(g.sample([1, 2, 3], 5)) == 5
    with pytest.raises(ValueError, match="non-negative"):
        g.sample([1], -1)


def _make_xlsx(path, *, shared=True, sheet_target="worksheets/sheet1.xml", include_sheet=True, include_rel=True):
    workbook = (
        '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
        + ('<sheet name="Sheet1" sheetId="1" r:id="rId1"/>' if include_sheet else '')
        + "</sheets></workbook>"
    )
    rels = (
        '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + (f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="{sheet_target}"/>' if include_rel else '')
        + "</Relationships>"
    )
    shared_xml = (
        '<?xml version="1.0"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<si><t>Name</t></si><si><t>Value</t></si><si><t>rich</t></si>"
        "<si><r><t>a</t></r><r><t>b</t></r></si></sst>"
    )
    sheet = (
        '<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>3</v></c></row>'
        '<row r="2"><c r="A2" t="inlineStr"><is><t>inline</t></is></c><c r="C2"><v>2.5</v></c><c r="D2" t="b"><v>1</v></c></row>'
        '<row r="3"><c r="A3" t="str"><v>formula</v></c><c r="B3" t="e"><v>#N/A</v></c><c r="C3"><v>text</v></c></row>'
        '<row r="4"><c r="A4"/><c r="B4" t="s"><v>2</v></c></row>'
        '<row r="5"><c><v>7</v></c></row>'
        "</sheetData></worksheet>"
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", rels)
        if shared:
            z.writestr("xl/sharedStrings.xml", shared_xml)
        z.writestr("xl/worksheets/sheet1.xml", sheet)


def test_xlsx_table_reader(tmp_path):
    assert xt._column_index("A1") == 0
    assert xt._column_index("AB12") == 27
    with pytest.raises(ValueError, match="unreadable cell reference"):
        xt._column_index("bad")
    root = ElementTree.fromstring(
        '<si xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><r><t>a</t></r><r><t>b</t></r></si>'
    )
    assert xt._text_of(root) == "ab"

    path = tmp_path / "book.xlsx"
    _make_xlsx(path)
    rows = xt.read_first_sheet(path)
    assert rows == [
        ["Name", "Value", "ab", None],
        ["inline", None, 2.5, True],
        ["formula", "#N/A", "text", None],
        [None, "rich", None, None],
        [7.0, None, None, None],
    ]
    with zipfile.ZipFile(path) as package:
        assert xt._shared_strings(package) == ["Name", "Value", "rich", "ab"]
        assert xt._first_sheet_path(package) == "xl/worksheets/sheet1.xml"

    no_shared = tmp_path / "no_shared.xlsx"
    _make_xlsx(no_shared, shared=False)
    with zipfile.ZipFile(no_shared) as package:
        assert xt._shared_strings(package) == []

    abs_target = tmp_path / "abs.xlsx"
    _make_xlsx(abs_target, sheet_target="/xl/worksheets/sheet1.xml")
    with zipfile.ZipFile(abs_target) as package:
        assert xt._first_sheet_path(package) == "xl/worksheets/sheet1.xml"

    no_sheet = tmp_path / "no_sheet.xlsx"
    _make_xlsx(no_sheet, include_sheet=False)
    with zipfile.ZipFile(no_sheet) as package:
        with pytest.raises(ValueError, match="no worksheet"):
            xt._first_sheet_path(package)

    no_rel = tmp_path / "no_rel.xlsx"
    _make_xlsx(no_rel, include_rel=False)
    with zipfile.ZipFile(no_rel) as package:
        with pytest.raises(ValueError, match="no relationship"):
            xt._first_sheet_path(package)

    assert xt.rows_as_dicts([]) == []
    dicts = xt.rows_as_dicts([
        ["K2HPO4\r\n(mM)", None, "A", "A", "  "],
        [1, 2, 3, 4, 5],
    ])
    assert dicts == [{"K2HPO4 (mM)": 1, "column2": 2, "A": 3, "A.2": 4, "column5": 5}]


def test_reproduce_compare_and_check(tmp_path, capsys):
    stamp = rep.runtime_stamp()
    assert set(stamp) == {"python", "implementation", "platform", "machine"}
    assert rep._relative_difference(1.0, 1.0) == 0.0
    assert rep.compare(True, False) == [{"path": "", "reason": "boolean differs", "expected": True, "actual": False}]
    assert rep.compare(True, True) == []
    assert rep.compare(None, 1)[0]["reason"] == "null differs"
    assert rep.compare(None, None) == []
    assert rep.compare(float("nan"), 1.0)[0]["reason"] == "nan mismatch"
    assert rep.compare(float("nan"), float("nan")) == []
    assert rep.compare(1.0, 1.0 + 1e-3)[0]["reason"] == "number outside tolerance"
    assert rep.compare(1.0, 1.0 + 1e-9) == []
    assert rep.compare("a", "b")[0]["reason"] == "string differs"
    assert rep.compare("a", 1)[0]["reason"] == "string differs"
    assert rep.compare({"a": 1}, {"a": 1, "b": 2})[0]["reason"] == "unexpected keys"
    assert rep.compare({"a": 1, "b": 2}, {"a": 1})[0]["reason"] == "missing keys"
    assert rep.compare({"a": 1}, [1])[0]["reason"] == "expected an object"
    assert rep.compare([1, 2], [1])[0]["reason"] == "array length differs"
    assert rep.compare([1], {"a": 1})[0]["reason"] == "expected an array"
    assert rep.compare({1, 2}, {1, 2})[0]["reason"] == "unsupported type"
    drift, where = rep.max_relative_difference({"a": 1.0, "b": [1.0, 2.0]}, {"a": 1.0, "b": [1.0, 2.1]})
    assert drift == pytest.approx(0.1 / 2.1) and where == "b[1]"
    assert rep.max_relative_difference(True, False) == (0.0, "")
    assert rep.max_relative_difference(float("nan"), 1.0) == (0.0, "")
    assert rep.max_relative_difference({"a": 1.0}, {"a": 1.0}) == (0.0, "")

    frozen = tmp_path / "frozen.json"
    frozen.write_text(json.dumps({"runtime": {"python": "old"}, "value": 1.0, "list": [1, 2]}))
    assert rep.check_frozen(frozen, {"runtime": {"python": "new"}, "value": 1.0 + 1e-9, "list": [1, 2]}) == 0
    assert "structure identical" in capsys.readouterr().out
    assert rep.check_frozen(frozen, {"runtime": {}, "value": 2.0, "list": [1]}) == 1
    assert "difference(s) outside tolerance" in capsys.readouterr().out
    many = tmp_path / "many.json"
    many.write_text(json.dumps({f"k{i}": 0.0 for i in range(11)}))
    assert rep.check_frozen(many, {f"k{i}": 1.0 for i in range(11)}) == 1
    assert "more" in capsys.readouterr().out


def test_build_cond00003_helpers_and_build(tmp_path, monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    p = tmp_path / "data.bin"
    p.write_bytes(b"hello")
    md5, sha = b3._digest(p)
    assert md5 == hashlib.md5(b"hello").hexdigest()
    assert sha == hashlib.sha256(b"hello").hexdigest()
    spec = {"name": "data.bin", "md5": md5, "sha256": sha, "bytes": 5, "file_id": 1}
    assert b3._verify(p, spec) == {"name": "data.bin", "bytes": 5, "md5": md5, "sha256": sha}
    with pytest.raises(SystemExit, match="MD5 mismatch"):
        b3._verify(p, {**spec, "md5": "bad"})
    with pytest.raises(SystemExit, match="SHA-256 mismatch"):
        b3._verify(p, {**spec, "sha256": "bad"})
    with pytest.raises(SystemExit, match="size mismatch"):
        b3._verify(p, {**spec, "bytes": 6})
    assert b3._ensure_file(tmp_path, spec) == p
    monkeypatch.setattr(b3.urllib.request, "urlretrieve", lambda url, path: Path(path).write_bytes(b"x"))
    got = b3._ensure_file(tmp_path / "raw", {"name": "missing.bin", "file_id": 9})
    assert got.exists() and got.read_bytes() == b"x"

    rows = [["Time", "c1", "c2"], [0.0, 1.0, 2.0], [1.0, None, 3.0], [None, 4.0, 5.0]]
    eval_rows = [
        ["Label", "Round", "Condition"],
        ["L1", "Round01_x", "Cond00003"],
        ["L2", "Round04_x", "Cond00003"],
        ["L3", "Round01_x", "Other"],
        [None, None, None],
    ]

    def fake_load(path, **kwargs):
        if str(path).endswith("eval.xlsx"):
            return _FakeWorkbook({"Sheet1": _FakeSheet(eval_rows)})
        return _FakeWorkbook({"Sheet1": _FakeSheet(rows)})

    monkeypatch.setattr(openpyxl, "load_workbook", fake_load)
    times, series = b3._read_curves(tmp_path / "curves.xlsx")
    assert times.tolist() == [0.0, 1.0]
    assert series["c1"][0] == 1.0 and math.isnan(series["c1"][1])
    assert series["c2"].tolist() == [2.0, 3.0]
    assert b3._condition_labels(tmp_path / "eval.xlsx") == ["L1"]

    canonical = tmp_path / "canonical.json"
    canonical.write_text(json.dumps({"observations": [
        {"independentUnitId": "u1|Round01", "timeHours": 0.5, "value": 1.0, "conditions": {"temperatureC": 37}},
        {"independentUnitId": "u1|Round01", "timeHours": 1.0, "value": 2.0},
    ]}))
    monkeypatch.setattr(b3, "CANONICAL_JSON", canonical)
    assert b3._canonical_points() == {"u1": {0.5: 1.0, 1.0: 2.0}}

    out = tmp_path / "out"
    monkeypatch.setattr(b3, "OUTPUT_DIR", out)
    times = np.linspace(0.5, 22.0, 45)
    values = np.linspace(1.0, 2.0, 45)
    monkeypatch.setattr(b3, "_ensure_file", lambda raw_dir, spec: tmp_path / spec["name"])
    monkeypatch.setattr(b3, "_verify", lambda path, spec: {"name": path.name, "bytes": 1, "md5": "m", "sha256": "s"})
    monkeypatch.setattr(b3, "_condition_labels", lambda path: ["L1", "missing", "short"])
    short = np.full(len(times), np.nan)
    short[:10] = values[:10]
    monkeypatch.setattr(b3, "_read_curves", lambda path: (
        times, {"L1": values, "short": short, "u1": values}))
    monkeypatch.setattr(b3, "_canonical_points", lambda: {"u1": {0.5: 1.0, 22.0: 2.0}})
    dataset = b3.build(tmp_path / "raw")
    assert dataset["metadata"]["selection"]["curveCount"] == 1
    assert dataset["metadata"]["selection"]["observationCount"] == 45
    assert len(dataset["observations"]) == 45
    assert (out / f"{b3.DATASET_ID}.json").exists()
    assert (out / f"{b3.DATASET_ID}.csv").exists()
    assert (out / "checksums.json").exists()

    monkeypatch.setattr(b3, "_canonical_points", lambda: {"u1": {0.5: 9.0}})
    with pytest.raises(SystemExit, match="cross-check failed"):
        b3.build(tmp_path / "raw")
    monkeypatch.setattr(b3, "_canonical_points", lambda: {"missing": {0.5: 1.0}})
    with pytest.raises(SystemExit, match="missing from Round01"):
        b3.build(tmp_path / "raw")
    monkeypatch.setattr(b3, "_canonical_points", lambda: {"u1": {99.0: 1.0}})
    with pytest.raises(SystemExit, match="canonical time"):
        b3.build(tmp_path / "raw")

    calls = []
    monkeypatch.setattr(b3, "build", lambda raw: calls.append(raw))
    assert b3.main(["--raw", str(tmp_path)]) == 0
    assert calls == [tmp_path]


def test_build_cond00007_helpers_and_build(tmp_path, monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    p = tmp_path / "data.bin"
    p.write_bytes(b"hello")
    md5, sha = b7._digest(p)
    spec = {"name": "data.bin", "md5": md5, "sha256": sha, "bytes": 5, "file_id": 1}
    assert b7._verify(p, spec)["bytes"] == 5
    with pytest.raises(SystemExit, match="MD5 mismatch"):
        b7._verify(p, {**spec, "md5": "bad"})
    with pytest.raises(SystemExit, match="SHA-256 mismatch"):
        b7._verify(p, {**spec, "sha256": "bad"})
    with pytest.raises(SystemExit, match="size mismatch"):
        b7._verify(p, {**spec, "bytes": 6})
    assert b7._ensure_file(tmp_path, spec) == p

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"abc"

    monkeypatch.setattr(b7.urllib.request, "urlopen", lambda req, timeout=180: FakeResp())
    got = b7._ensure_file(tmp_path / "raw", {"name": "new.bin", "file_id": 7})
    assert got.read_bytes() == b"abc"

    rows = [["Time", "c1"], [0.0, 1.0], [1.0, 2.0]]
    eval_rows = [
        ["Label", "Round", "Condition"],
        ["L1", "Round01_x", "Cond00007"],
        ["L2", "Round04_x", "Cond00007"],
        ["L3", "Round02_x", "Cond00007"],
        ["L4", "Round01_x", "Other"],
        [None, None, None],
    ]

    def fake_load(path, **kwargs):
        if str(path).endswith("eval.xlsx"):
            return _FakeWorkbook({"Sheet1": _FakeSheet(eval_rows)})
        return _FakeWorkbook({"Sheet1": _FakeSheet(rows)})

    monkeypatch.setattr(openpyxl, "load_workbook", fake_load)
    times, series = b7._read_curves(tmp_path / "curves.xlsx")
    assert times.tolist() == [0.0, 1.0] and series["c1"].tolist() == [1.0, 2.0]
    assert b7._condition_labels(tmp_path / "eval.xlsx") == {"Round01": ["L1"], "Round04": ["L2"]}

    out = tmp_path / "out"
    monkeypatch.setattr(b7, "OUTPUT_DIR", out)
    times = np.linspace(0.5, 22.0, 45)
    vals = np.linspace(1.0, 2.0, 45)
    monkeypatch.setattr(b7, "_ensure_file", lambda raw_dir, spec: tmp_path / spec["name"])
    monkeypatch.setattr(b7, "_verify", lambda path, spec: {"name": path.name, "bytes": 1, "md5": "m", "sha256": "s"})
    monkeypatch.setattr(b7, "_condition_labels", lambda path: {
        "Round01": ["L1", "missing", "short"], "Round04": ["L2"]})
    short = np.full(len(times), np.nan)
    short[:10] = vals[:10]
    monkeypatch.setattr(b7, "_read_curves", lambda path: (
        times, {"L1": vals, "short": short, "L2": vals}))
    dataset = b7.build(tmp_path / "raw")
    assert dataset["metadata"]["selection"]["curvesPerRound"] == {"Round01": 1, "Round04": 1}
    assert dataset["metadata"]["selection"]["observationCount"] == 90
    assert len(dataset["observations"]) == 90
    assert (out / f"{b7.DATASET_ID}.json").exists()
    assert (out / f"{b7.DATASET_ID}.csv").exists()
    assert (out / "checksums.json").exists()

    calls = []
    monkeypatch.setattr(b7, "build", lambda raw: calls.append(raw))
    assert b7.main(["--raw", str(tmp_path)]) == 0
    assert calls == [tmp_path]


def test_build_external_helpers_and_build(tmp_path, monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    bed = pytest.importorskip("validation.tools.build_external_dataset")
    info_rows = [
        ["Curve", "Medium", "Species"],
        ["c1", "SW_c00003", "Ec"],
        ["c2", "SW_c00003", "Ec"],
        [None, None, None],
    ]
    curve_rows = [
        ["Time", "c1", "c2"],
        [0.5, 0.1, 0.2],
        [1.0, 0.3, 0.4],
        [1.5, None, 0.5],
        [25.0, 9.0, 9.0],
        [None, 1.0, 1.0],
    ]

    def fake_load(path, **kwargs):
        if Path(path).name.startswith("Info"):
            return _FakeWorkbook({"Sheet1": _FakeSheet(info_rows)})
        return _FakeWorkbook({"Sheet1": _FakeSheet(curve_rows)})

    monkeypatch.setattr(openpyxl, "load_workbook", fake_load)
    info = bed._info_rows(tmp_path)
    assert info == {
        "c1": {"medium": "SW_c00003", "abbreviation": "Ec"},
        "c2": {"medium": "SW_c00003", "abbreviation": "Ec"},
    }
    curves = bed._curves(tmp_path, {"c1", "c2"})
    assert curves["c1"] == {0.5: 0.1, 1.0: 0.3}
    assert curves["c2"] == {0.5: 0.2, 1.0: 0.4, 1.5: 0.5}
    assert bed._curves(tmp_path, {"zzz"}) == {"zzz": {}}

    times = [0.5 + 0.5 * i for i in range(48)]
    series = {
        f"c{m}_{i}": {t: 0.1 + 0.02 * j for j, t in enumerate(times)}
        for m in bed.MEDIA for i in range(12)
    }
    info = {f"c{m}_{i}": {"medium": m, "abbreviation": "Ec"} for m in bed.MEDIA for i in range(12)}
    info["other"] = {"medium": "SW_c00003", "abbreviation": "Sa"}
    info["non_ec"] = {"medium": "SW_c00003", "abbreviation": "Sa"}
    info["other_medium"] = {"medium": "XX", "abbreviation": "Ec"}
    monkeypatch.setattr(bed, "_info_rows", lambda raw: info)
    monkeypatch.setattr(bed, "_curves", lambda raw, wanted: {c: series[c] for c in wanted})
    dataset = bed.build(tmp_path)
    assert len(dataset["metadata"]["media"]) == 5
    assert all(m["curveCount"] == 12 for m in dataset["metadata"]["media"])
    assert all(m["trainingCurves"] == 10 and m["developmentCurves"] == 2 for m in dataset["metadata"]["media"])
    assert len(dataset["observations"]) == 5 * 12 * 48
    assert {row["role"] for row in dataset["observations"]} == {"training", "validation"}

    monkeypatch.setattr(bed, "_info_rows", lambda raw: {"c1": {"medium": bed.MEDIA[0], "abbreviation": "Ec"}})
    with pytest.raises(SystemExit, match="has only"):
        bed.build(tmp_path)
    info2 = {f"c{m}_{i}": {"medium": m, "abbreviation": "Ec"} for m in bed.MEDIA for i in range(6)}
    monkeypatch.setattr(bed, "_info_rows", lambda raw: info2)
    monkeypatch.setattr(bed, "_curves", lambda raw, wanted: {c: {} for c in wanted})
    with pytest.raises(SystemExit, match="too few complete curves"):
        bed.build(tmp_path)
    flat = {f"c{m}_{i}": {t: 0.1 for t in times} for m in bed.MEDIA for i in range(6)}
    monkeypatch.setattr(bed, "_curves", lambda raw, wanted: {c: flat[c] for c in wanted})
    with pytest.raises(SystemExit, match="below"):
        bed.build(tmp_path)
    short_times = [0.5] + [1.0 + 0.5 * i for i in range(28)] + [24.0]
    short = {
        f"c{m}_{i}": {t: 0.1 + 0.02 * j for j, t in enumerate(short_times)}
        for m in bed.MEDIA for i in range(6)
    }
    monkeypatch.setattr(bed, "_curves", lambda raw, wanted: {c: short[c] for c in wanted})
    with pytest.raises(SystemExit, match="usable points"):
        bed.build(tmp_path)
    early_peak = {
        f"c{m}_{i}": {t: (0.0 if j == 0 else (1.0 if j == 10 else 0.5))
                      for j, t in enumerate(times)}
        for m in bed.MEDIA for i in range(6)
    }
    monkeypatch.setattr(bed, "_curves", lambda raw, wanted: {c: early_peak[c] for c in wanted})
    with pytest.raises(SystemExit, match="before its peak"):
        bed.build(tmp_path)

    dataset = {"observations": [{"independentUnitId": "c1", "timeHours": 0.5, "value": 0.1}],
               "metadata": {"source": {"title": "x"}}}
    monkeypatch.setattr(bed, "build", lambda raw: dataset)
    out = tmp_path / "out"
    monkeypatch.setattr(bed, "OUTPUT_DIR", out)
    monkeypatch.setattr(sys, "argv", ["prog", "--raw", str(tmp_path)])
    assert bed.main() == 0
    assert (out / f"{bed.DATASET_ID}.json").exists()
    assert (out / f"{bed.DATASET_ID}.csv").exists()
    assert (out / "checksums.json").exists()


def test_build_foerster_describe_and_main(tmp_path, monkeypatch):
    assert bf.describe("22_3_2015_WT_AZ.txt") == dict(
        file="22_3_2015_WT_AZ.txt", date_code="22_3_2015", strain="DG666",
        antibiotic="azithromycin", group="wild_type_DG666",
    )
    assert bf.describe("22_5_2015_WHOG_CIP.txt") == dict(
        file="22_5_2015_WHOG_CIP.txt", date_code="22_5_2015", strain="WHOG",
        antibiotic="ciprofloxacin", group="WHO_panel_ciprofloxacin",
    )
    with pytest.raises(ValueError, match="unrecognised"):
        bf.describe("bad.txt")

    data = tmp_path / "data"
    raw = data / "raw"
    raw.mkdir(parents=True)
    (raw / "22_3_2015_WT_AZ.txt").write_text(
        "count\tdilution\tantibiotic.conc\thours\n10\t100\t0.5\t0\n0\t100\t0.5\t1\n"
    )
    (raw / "22_5_2015_WHOG_CIP.txt").write_text(
        "count\tdilution\tantibiotic.conc\thours\n20\t100\t1.0\t0\n"
    )
    (raw / "samplenames_wt.txt").write_text("x\n")
    (data / "stage1-slopes-r.csv").write_text("a\n")
    (data / "README.md").write_text("readme\n")
    fixture = tmp_path / "fixture.json"
    row = {
        "table": "S1", "row": 1, "antibiotic": "azithromycin", "strain": "DG666",
        "kappa": 1.0, "psiMaxPerHour": 0.4, "psiMinPerHour": -1.2, "zMicMicrogramPerMl": 1.0,
        "kappaSe": 0.1, "psiMaxSePerHour": 0.1, "psiMinSePerHour": 0.1, "zMicSeMicrogramPerMl": 0.1,
    }
    row2 = {**row, "table": "S2", "row": 19, "antibiotic": "ciprofloxacin", "strain": "WHOG"}
    fixture.write_text(json.dumps({
        "source": {"title": "x"}, "inclusionRule": "rule", "interpretationLimit": "limit",
        "includedRows": [row, row2],
    }))
    monkeypatch.setattr(bf, "DATA", data)
    monkeypatch.setattr(bf, "RAW", raw)
    monkeypatch.setattr(bf, "FIXTURE", fixture)
    assert bf.main() == 0
    out_csv = data / "foerster-2016-timekill-v1.csv"
    rows = list(csv.DictReader(out_csv.open()))
    assert len(rows) == 3
    assert rows[0]["file"] == "22_3_2015_WT_AZ.txt" and rows[0]["group"] == "wild_type_DG666"
    assert rows[0]["antibiotic"] == "azithromycin" and rows[0]["strain"] == "DG666"
    assert rows[0]["date_code"] == "22_3_2015" and rows[0]["dose_mg_l"] == "0.5"
    assert rows[0]["cfu_per_ml"] == "100000.0" and rows[0]["censored"] == "0"
    assert rows[1]["cfu_per_ml"] == "100.0" and rows[1]["censored"] == "1"
    mapping = json.loads((data / "published-parameter-mapping.json").read_text())
    assert len(mapping["rows"]) == 2
    assert mapping["rows"][0]["file"] == "22_3_2015_WT_AZ.txt"
    assert mapping["rows"][0]["published"]["psiMax"] == 0.4
    checks = json.loads((data / "checksums.json").read_text())
    assert checks["files"] == 3 and checks["raw_files"] == 2
    assert "foerster-2016-timekill-v1.csv" in checks["sha256"]
    assert "stage1-slopes-r.csv" in checks["sha256"] and "README.md" in checks["sha256"]

    fixture2 = tmp_path / "fixture2.json"
    fixture2.write_text(json.dumps({
        "source": {}, "inclusionRule": "", "interpretationLimit": "",
        "includedRows": [{**row, "row": 99}],
    }))
    monkeypatch.setattr(bf, "FIXTURE", fixture2)
    with pytest.raises(SystemExit, match="no raw file mapped"):
        bf.main()
    fixture3 = tmp_path / "fixture3.json"
    fixture3.write_text(json.dumps({
        "source": {}, "inclusionRule": "", "interpretationLimit": "",
        "includedRows": [{**row, "antibiotic": "ciprofloxacin"}],
    }))
    monkeypatch.setattr(bf, "FIXTURE", fixture3)
    with pytest.raises(SystemExit, match="antibiotic mismatch"):
        bf.main()
