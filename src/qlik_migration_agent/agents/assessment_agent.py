"""Assessment agent: complexity score and retire/migrate disposition
per sheet. Retire is a valid outcome: a low-usage, non-critical sheet is
not rebuilt just because it exists.
"""
from ..models import Assessment
from .base import BaseAgent


class AssessmentAgent(BaseAgent):
    name = "assessment"

    def run(self, context):
        inventory = context["inventory"]
        kb_limitations = {item["construct"] for item in
                          self.tools.call("lookup_kb", {"kind": "limitations", "key": ""})}
        assessments = []
        for app in inventory.apps:
            for sheet in app.sheets:
                assessments.append(self._assess(app, sheet, kb_limitations))
        context["assessments"] = assessments
        migrate = sum(1 for a in assessments if a.disposition == "migrate")
        self.log.info("assessment: %d sheets, %d migrate, %d retire",
                      len(assessments), migrate, len(assessments) - migrate)
        return context

    def _assess(self, app, sheet, kb_limitations):
        w = self.config.complexity_weights
        expressions = [e for v in sheet.visuals for e in v.expressions]
        set_analysis = sum(1 for e in expressions if "{" in e and "}" in e)
        unsupported_visuals = 0
        for visual in sheet.visuals:
            entry = self.tools.call("lookup_kb", {"kind": "visual", "key": visual.type})
            if entry is None or not entry.get("supported", False):
                unsupported_visuals += 1
        unsupported_expr = 0
        for expr in expressions:
            for construct in ("Aggr(", "ApplyMap(", "Peek(", "Previous("):
                if construct.lower() in expr.lower():
                    unsupported_expr += 1
                    break
        counts = {"visuals": len(sheet.visuals), "expressions": len(expressions),
                  "set_analysis": set_analysis,
                  "unsupported": unsupported_visuals + unsupported_expr,
                  "connections": len(app.data_connections)}
        score = min(100,
                    counts["visuals"] * w["per_visual"]
                    + counts["expressions"] * w["per_expression"]
                    + counts["set_analysis"] * w["per_set_analysis"]
                    + counts["unsupported"] * w["per_unsupported"]
                    + counts["connections"] * w["per_connection"])
        reasons = []
        if (sheet.monthly_views <= self.config.retire_max_monthly_views
                and sheet.criticality != "high"):
            disposition = "retire"
            reasons.append(f"monthly views {sheet.monthly_views} at or below the retire "
                           f"threshold {self.config.retire_max_monthly_views} and "
                           f"criticality is {sheet.criticality}")
        else:
            disposition = "migrate"
            reasons.append(f"monthly views {sheet.monthly_views}, "
                           f"criticality {sheet.criticality}")
        if counts["unsupported"]:
            reasons.append(f"{counts['unsupported']} unsupported construct(s) need a "
                           "redesign decision; they are named by the mapping agent")
        return Assessment(app_id=app.id, sheet_id=sheet.id, sheet_name=sheet.name,
                          score=score, band=self.config.band_for(score),
                          disposition=disposition, reasons=reasons, counts=counts)
