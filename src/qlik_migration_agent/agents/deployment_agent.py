"""Deployment agent: produces a dry-run deploy plan, and only after
the human approval gate has an approved record.

Dry-run only, by design and by config (deploy_dry_run_only): the plan
lists the QuickSight API calls that a real deployment would make, in
order, each marked dry_run. No AWS call is made from this repo.
"""
from ..exceptions import ApprovalError
from .approval import require_approval
from .base import BaseAgent


class DeploymentAgent(BaseAgent):
    name = "deployment"

    def run(self, context):
        if not self.config.deploy_dry_run_only:
            raise ApprovalError("this build only supports dry-run deployment plans; "
                                "deploy_dry_run_only must stay true")
        approval = require_approval(context["artifact_dir"])
        artifacts = context["artifacts"]
        steps = []
        for app_id, dataset in sorted(artifacts["datasets"].items()):
            steps.append({"action": "CreateDataSet", "dry_run": True,
                          "DataSetId": dataset["DataSetId"], "Name": dataset["Name"]})
        for sheet_id, analysis in sorted(artifacts["analyses"].items()):
            steps.append({"action": "CreateAnalysis", "dry_run": True,
                          "AnalysisId": analysis["AnalysisId"], "Name": analysis["Name"],
                          "DataSetId": analysis["DataSetId"],
                          "visuals": len(analysis["visuals"]),
                          "calculated_fields": len(analysis["calculated_fields"])})
            steps.append({"action": "CreateDashboardFromAnalysis", "dry_run": True,
                          "AnalysisId": analysis["AnalysisId"]})
        plan = {"status": "dry_run_plan", "approved_by": approval["approver"],
                "approved_at": approval["decided_at"],
                "note": "Dry-run only. No AWS API calls were made; these are the "
                        "calls a deployment would make, in order.",
                "steps": steps}
        self.tools.call("write_artifact", {"name": "deploy_plan.json", "content": plan})
        context["deploy_plan"] = plan
        self.log.info("deployment: dry-run plan with %d steps (approved by %s)",
                      len(steps), approval["approver"])
        return context
