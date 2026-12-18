"""Parity checks between the Qlik source inventory and the built
QuickSight artifacts. A failed check does not crash the run: the sheet
is quarantined with the reason, and the run reports it.
"""
import logging
import re

log = logging.getLogger(__name__)

FIELD_TOKEN_RE = re.compile(r"\{([A-Za-z_][\w]*)\}")


def run_parity(inventory, assessments, mappings, artifacts):
    """artifacts: {"datasets": {app_id: def}, "analyses": {sheet_id: def}}.

    Returns {"status": "pass"|"fail", "checks": [...], "quarantine": [...]}.
    """
    checks, quarantine = [], []

    def record(name, ok, detail):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        if not ok:
            log.warning("parity check failed: %s: %s", name, detail)

    migrate = {a.sheet_id: a for a in assessments if a.disposition == "migrate"}
    analyses = artifacts.get("analyses", {})
    datasets = artifacts.get("datasets", {})

    record("analysis_count", set(analyses) == set(migrate),
           f"built analyses for {sorted(analyses)} vs migrate sheets {sorted(migrate)}")
    if set(analyses) != set(migrate):
        for sheet_id in set(migrate) - set(analyses):
            quarantine.append({"sheet_id": sheet_id, "reason": "no analysis artifact built"})
        for sheet_id in set(analyses) - set(migrate):
            quarantine.append({"sheet_id": sheet_id, "reason": "analysis built for a sheet not marked migrate"})

    mapping_by_sheet = {m.sheet_id: m for m in mappings}
    for sheet_id, assessment in sorted(migrate.items()):
        sheet = next(s for s in inventory.sheets if s.id == sheet_id)
        mapping = mapping_by_sheet.get(sheet_id)
        analysis = analyses.get(sheet_id)
        if mapping is None or analysis is None:
            continue
        unsupported_visuals = sum(1 for v in mapping.visuals if v.status == "unsupported")
        built_visuals = len(analysis["visuals"])
        record(f"visual_count:{sheet_id}",
               built_visuals + unsupported_visuals == len(sheet.visuals),
               f"built {built_visuals} + unsupported {unsupported_visuals} "
               f"vs source {len(sheet.visuals)}")
        if built_visuals + unsupported_visuals != len(sheet.visuals):
            quarantine.append({"sheet_id": sheet_id,
                               "reason": "visual count does not reconcile with source"})

        total_expr = len(mapping.expressions)
        accounted = sum(1 for e in mapping.expressions
                        if e.status in ("translated", "partial", "unsupported"))
        record(f"expression_coverage:{sheet_id}", accounted == total_expr,
               f"{accounted} of {total_expr} expressions accounted for "
               "(translated, partial or named unsupported)")
        if accounted != total_expr:
            quarantine.append({"sheet_id": sheet_id,
                               "reason": "some expressions are unaccounted for"})

        app = inventory.app_for_sheet(sheet_id)
        dataset = datasets.get(app.id, {})
        dataset_fields = {f["name"] for f in dataset.get("fields", [])}
        used = set()
        for e in mapping.expressions:
            if e.translated:
                used |= set(FIELD_TOKEN_RE.findall(e.translated))
        for visual in sheet.visuals:
            used |= set(visual.dimensions)
        missing = used - dataset_fields
        record(f"field_coverage:{sheet_id}", not missing,
               f"fields used {sorted(used)}; missing from dataset: {sorted(missing)}")
        if missing:
            quarantine.append({"sheet_id": sheet_id,
                               "reason": f"fields missing from dataset: {sorted(missing)}"})

    status = "pass" if all(c["ok"] for c in checks) else "fail"
    return {"status": status, "checks": checks, "quarantine": quarantine,
            "summary": {"checks": len(checks),
                        "failed": sum(1 for c in checks if not c["ok"]),
                        "quarantined_sheets": sorted({q["sheet_id"] for q in quarantine})}}
