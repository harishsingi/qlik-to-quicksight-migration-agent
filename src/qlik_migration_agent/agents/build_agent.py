"""Build agent: emits QuickSight dataset and analysis definitions as
JSON artifacts through the write_artifact tool. These are definitions
in the shape of the QuickSight API payloads (DataSet / Analysis
structures), written to disk locally; creating real resources in AWS is
the deployment agent's dry-run plan, never an implicit side effect.
"""
from .base import BaseAgent


class BuildAgent(BaseAgent):
    name = "build"

    def run(self, context):
        inventory = context["inventory"]
        mapping_by_sheet = {m.sheet_id: m for m in context["mappings"]}
        artifacts = {"datasets": {}, "analyses": {}}
        for app in inventory.apps:
            dataset = {
                "DataSetId": f"ds-{app.id}",
                "Name": f"{app.name} Dataset",
                "ImportMode": "SPICE",
                "source_connections": app.data_connections,
                "fields": [{"name": f, "type": "STRING"} for f in app.fields],
            }
            artifacts["datasets"][app.id] = dataset
            self.tools.call("write_artifact",
                            {"name": f"dataset-{app.id}.json", "content": dataset})
            for sheet in app.sheets:
                mapping = mapping_by_sheet.get(sheet.id)
                if mapping is None:
                    continue
                analysis = self._analysis(app, sheet, mapping)
                artifacts["analyses"][sheet.id] = analysis
                self.tools.call("write_artifact",
                                {"name": f"analysis-{sheet.id}.json",
                                 "content": analysis})
        context["artifacts"] = artifacts
        self.log.info("build: %d datasets, %d analyses",
                      len(artifacts["datasets"]), len(artifacts["analyses"]))
        return context

    @staticmethod
    def _analysis(app, sheet, mapping):
        visual_by_id = {v.id: v for v in sheet.visuals}
        visuals = []
        for vm in mapping.visuals:
            if vm.status != "mapped":
                continue
            source = visual_by_id[vm.visual_id]
            visuals.append({
                "VisualId": vm.visual_id,
                "type": vm.target_type,
                "title": source.title,
                "dimensions": source.dimensions,
            })
        calculated = [{"name": f"calc_{i + 1}", "expression": e.translated,
                       "source_expression": e.source, "status": e.status}
                      for i, e in enumerate(mapping.expressions) if e.translated]
        return {
            "AnalysisId": f"an-{sheet.id}",
            "Name": f"{app.name} / {sheet.name}",
            "DataSetId": f"ds-{app.id}",
            "visuals": visuals,
            "calculated_fields": calculated,
            "unsupported_items": mapping.unsupported,
            "mapping_explanation": mapping.explanation,
        }
