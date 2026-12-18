"""Validation agent: runs parity between the source inventory and the
built artifacts through the run_parity_check tool. Failures quarantine
the affected sheets with reasons; the report is written as an artifact.
"""
from .base import BaseAgent


class ValidationAgent(BaseAgent):
    name = "validation"

    def run(self, context):
        report = self.tools.call("run_parity_check", {
            "inventory": context["inventory"],
            "assessments": context["assessments"],
            "mappings": context["mappings"],
            "artifacts": context["artifacts"],
        })
        context["parity_report"] = report
        self.tools.call("write_artifact",
                        {"name": "parity_report.json", "content": report})
        self.log.info("validation: parity %s (%d checks, %d failed, quarantine %s)",
                      report["status"], report["summary"]["checks"],
                      report["summary"]["failed"],
                      report["summary"]["quarantined_sheets"])
        return context
