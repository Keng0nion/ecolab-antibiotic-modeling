#!/usr/bin/env python3
"""Build the normalised Foerster et al. (2016) time-kill dataset from the vendored raw files.

Source
------
Foerster S, Unemo M, Hathaway LJ, Low N, Althaus CL (2016). "Time-kill curve
analysis and pharmacodynamic modelling for in vitro evaluation of antimicrobials
against Neisseria gonorrhoeae." BMC Microbiology 16:216.
doi:10.1186/s12866-016-0838-9.  Data and R code: https://github.com/sunnivas/PDfunction
(branch ``Reproduce``, commit 091da6075b73fc43cda89499e8b683f8db62da0e, GPL-3.0).

Raw files (copied verbatim into ``raw/``):
  * 18 wild-type DG666 experiments (nine antibiotics x two experiments) from
    ``SupplementaryMaterial/TableS1/data`` (identical to ``Table1/data``);
  * five WHO reference strains treated with ciprofloxacin from
    ``SupplementaryMaterial/TableS2/data`` (the 22_5_2015 files; the Table1 copies
    of WHOK/WHOL are different, earlier experiments and do not reproduce Table S2);
  * ``samplenames_wt.txt`` and ``samplenames_panel.txt``.

Normalisation rules (identical to the paper's scripts):
  * colony count ``CFU/mL = count * dilution * 100``; zero counts are set to the
    detection limit 100 CFU/mL and flagged ``censored = 1`` when ``CFU/mL <= 100``;
  * all rows of the raw files are kept, including the pre-culture ``hours = -4``
    rows; the analysis window (0-6 h) is applied by the consumer.

Outputs (in ``validation/datasets/foerster-2016-timekill-v1``):
  * ``foerster-2016-timekill-v1.csv`` -- long table of all raw observations;
  * ``published-parameter-mapping.json`` -- the 20 informative published rows of
    Tables S1/S2 (from ``data/fixtures/foerster-2016-identifiable-parameter-references.json``)
    with the raw file each row corresponds to;
  * ``checksums.json`` -- SHA-256 of the raw files and of the normalised CSV.

Usage:
    python validation/tools/build_foerster_dataset.py
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "validation" / "datasets" / "foerster-2016-timekill-v1"
RAW = DATA / "raw"
FIXTURE = ROOT / "data" / "fixtures" / "foerster-2016-identifiable-parameter-references.json"

ANTIBIOTIC = {
    "AZ": "azithromycin", "CX": "cefixime", "CT": "ceftriaxone", "Chlor": "chloramphenicol",
    "Gen": "gentamicin", "Pen": "penicillin", "Spec": "spectinomycin",
    "Tet": "tetracycline", "CIP": "ciprofloxacin",
}

# published row -> raw file, established by refitting every file with censReg + drc
# (research-audit/check_foerster_censreg.R) and matching the four parameters.
ROW_FILE = {
    ("S1", 1): "22_3_2015_WT_AZ.txt", ("S1", 2): "23_3_2015_WT_AZ.txt",
    ("S1", 4): "22_3_2015_WT_CX.txt", ("S1", 6): "22_3_2015_WT_CT.txt",
    ("S1", 7): "19_3_2015_WT_Chlor.txt", ("S1", 8): "22_3_2015_WT_Chlor.txt",
    ("S1", 10): "22_3_2015_WT_Gen.txt", ("S1", 11): "19_3_2015_WT_Pen.txt",
    ("S1", 12): "22_3_2015_WT_Pen.txt", ("S1", 13): "19_3_2015_WT_Spec.txt",
    ("S1", 14): "22_3_2015_WT_Spec.txt", ("S1", 15): "19_3_2015_WT_Tet.txt",
    ("S1", 16): "22_3_2015_WT_Tet.txt", ("S1", 17): "19_3_2015_WT_CIP.txt",
    ("S1", 18): "22_3_2015_WT_CIP.txt",
    ("S2", 19): "22_5_2015_WHOG_CIP.txt", ("S2", 20): "22_5_2015_WHOK_CIP.txt",
    ("S2", 21): "22_5_2015_WHOL_CIP.txt", ("S2", 22): "22_5_2015_WHOM_CIP.txt",
    ("S2", 23): "22_5_2015_WHON_CIP.txt",
}


def describe(name: str) -> dict:
    stem = name[:-4]
    parts = stem.split("_")
    if len(parts) >= 5 and parts[3] == "WT":
        date, code, strain = "_".join(parts[:3]), parts[4], "DG666"
        antibiotic = ANTIBIOTIC[code]
        group = "wild_type_DG666"
    elif len(parts) >= 5 and parts[3].startswith("WHO"):
        date, strain, code = "_".join(parts[:3]), parts[3], parts[4]
        antibiotic = ANTIBIOTIC[code]
        group = "WHO_panel_ciprofloxacin"
    else:
        raise ValueError(f"unrecognised raw file name: {name}")
    return dict(file=name, date_code=date, strain=strain, antibiotic=antibiotic, group=group)


def main() -> int:
    raw_files = sorted(p for p in RAW.glob("*.txt") if not p.name.startswith("samplenames"))
    rows = []
    checks = {}
    for p in sorted(RAW.glob("*")):
        checks[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
    for p in raw_files:
        meta = describe(p.name)
        with p.open(newline="") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                r = {(k.strip() if k else k): v for k, v in r.items()}
                count = float(r["count"]); dilution = float(r["dilution"])
                cfu = count * dilution * 100.0
                rows.append(dict(
                    file=meta["file"], group=meta["group"], antibiotic=meta["antibiotic"], strain=meta["strain"],
                    date_code=meta["date_code"], dose_mg_l=repr(float(r["antibiotic.conc"])),
                    time_h=repr(float(r["hours"])), count=int(round(count)), dilution=int(round(dilution)),
                    cfu_per_ml=repr(cfu if cfu > 0 else 100.0), censored=int(cfu <= 100.0),
                ))
    out_csv = DATA / "foerster-2016-timekill-v1.csv"
    with out_csv.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

    fixture = json.loads(FIXTURE.read_text())
    mapping = []
    for row in fixture["includedRows"]:
        key = (row["table"], row["row"])
        f = ROW_FILE.get(key)
        if f is None:
            raise SystemExit(f"no raw file mapped to published row {key}")
        meta = describe(f)
        mapping.append(dict(table=row["table"], row=row["row"], file=f, antibiotic=row["antibiotic"],
                            strain=row["strain"], published=dict(
                                kappa=row["kappa"], psiMax=row["psiMaxPerHour"], psiMin=row["psiMinPerHour"],
                                zMIC=row["zMicMicrogramPerMl"]),
                            publishedSe=dict(kappa=row["kappaSe"], psiMax=row["psiMaxSePerHour"],
                                             psiMin=row["psiMinSePerHour"], zMIC=row["zMicSeMicrogramPerMl"])))
        if meta["antibiotic"] != row["antibiotic"]:
            raise SystemExit(f"antibiotic mismatch for {key}: {meta['antibiotic']} vs {row['antibiotic']}")
    (DATA / "published-parameter-mapping.json").write_text(json.dumps(dict(
        source=fixture["source"], inclusionRule=fixture["inclusionRule"],
        interpretationLimit=fixture["interpretationLimit"], rows=mapping), indent=2))

    checks["foerster-2016-timekill-v1.csv"] = hashlib.sha256(out_csv.read_bytes()).hexdigest()
    for ref in ("stage1-slopes-r.csv", "drc-parameters-r.csv", "README.md"):
        rp = DATA / ref
        if rp.exists():
            checks[ref] = hashlib.sha256(rp.read_bytes()).hexdigest()
    (DATA / "checksums.json").write_text(json.dumps(dict(
        dataset="foerster-2016-timekill-v1", repository="https://github.com/sunnivas/PDfunction",
        branch="Reproduce", commit="091da6075b73fc43cda89499e8b683f8db62da0e", license="GPL-3.0",
        files=len(rows), raw_files=len(raw_files), sha256=checks), indent=2))
    print(f"wrote {out_csv.name}: {len(rows)} rows from {len(raw_files)} raw files; mapping rows {len(mapping)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
