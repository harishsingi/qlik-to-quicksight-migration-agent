"""Mapping agent: converts Qlik constructs to QuickSight using the
knowledge base, through the lookup_kb tool. Unsupported constructs are
named explicitly with the KB reason; nothing is guessed. The LLM only
writes the plain-English explanation of the finished mapping.
"""
from ..llm import build_explanation_prompt
from ..models import SheetMapping, VisualMapping
from ..translator import translate_expression
from .base import BaseAgent


class MappingAgent(BaseAgent):
    name = "mapping"

    def __init__(self, tools, config, llm, kb):
        super().__init__(tools, config)
        self.llm = llm
        self.kb = kb

    def run(self, context):
        inventory = context["inventory"]
        migrate_ids = {a.sheet_id for a in context["assessments"]
                       if a.disposition == "migrate"}
        mappings = []
        for app in inventory.apps:
            for sheet in app.sheets:
                if sheet.id not in migrate_ids:
                    continue
                mappings.append(self._map_sheet(app, sheet))
        context["mappings"] = mappings
        self.log.info("mapping: %d sheets mapped", len(mappings))
        return context

    def _map_sheet(self, app, sheet):
        mapping = SheetMapping(app_id=app.id, sheet_id=sheet.id)
        for visual in sheet.visuals:
            entry = self.tools.call("lookup_kb", {"kind": "visual", "key": visual.type})
            if entry is None:
                mapping.visuals.append(VisualMapping(
                    visual.id, visual.type, None, "unsupported",
                    [f"visual type '{visual.type}' has no knowledge base entry; "
                     "not guessed, flagged for manual review"]))
                mapping.unsupported.append(
                    f"visual {visual.id} ({visual.type}): no KB entry")
            elif entry.get("supported"):
                mapping.visuals.append(VisualMapping(
                    visual.id, visual.type, entry["quicksight"], "mapped",
                    [entry["notes"]]))
            else:
                mapping.visuals.append(VisualMapping(
                    visual.id, visual.type, None, "unsupported", [entry["notes"]]))
                mapping.unsupported.append(
                    f"visual {visual.id} ({visual.type}): {entry['notes']}")
            for expr in visual.expressions:
                result = translate_expression(expr, self.kb, app.fields)
                mapping.expressions.append(result)
                if result.status == "unsupported":
                    mapping.unsupported.append(
                        f"expression '{expr}': {'; '.join(result.notes)}")
        payload = {
            "app": app.name, "sheet": sheet.name,
            "visuals_total": len(mapping.visuals),
            "visuals_mapped": sum(1 for v in mapping.visuals if v.status == "mapped"),
            "expressions_total": len(mapping.expressions),
            "expressions_translated": sum(
                1 for e in mapping.expressions if e.status == "translated"),
            "unsupported": mapping.unsupported,
            "partial": [e.source for e in mapping.expressions if e.status == "partial"],
        }
        mapping.explanation = self.llm.complete(
            build_explanation_prompt(payload))["text"]
        return mapping
