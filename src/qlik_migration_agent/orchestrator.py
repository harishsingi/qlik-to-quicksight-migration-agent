"""Orchestrator: runs the agents in order and owns the run report.

inventory -> assessment -> mapping -> build -> validation -> approval
request. The deployment agent is deliberately NOT part of the default
run: it only runs through run_deployment(), after a human approval
record exists. That separation is the approval gate.
"""
import dataclasses
import logging
from pathlib import Path

from .agents import (AssessmentAgent, BuildAgent, DeploymentAgent,
                     InventoryAgent, MappingAgent, ValidationAgent,
                     write_approval_request)
from .knowledge import KnowledgeBase
from .llm import get_llm
from .tools import ToolRegistry

log = logging.getLogger(__name__)


class MigrationOrchestrator:
    def __init__(self, config, kb=None):
        self.config = config
        self.kb = kb or KnowledgeBase(config.kb_dir)
        self.llm = get_llm(config.llm_backend)

    def run(self, inventory_path, output_dir):
        output_dir = Path(output_dir)
        tools = ToolRegistry(self.kb, output_dir)
        context = {"inventory_path": Path(inventory_path),
                   "artifact_dir": output_dir}
        for agent in (InventoryAgent(tools, self.config),
                      AssessmentAgent(tools, self.config),
                      MappingAgent(tools, self.config, self.llm, self.kb),
                      BuildAgent(tools, self.config),
                      ValidationAgent(tools, self.config)):
            log.info("running agent: %s", agent.name)
            context = agent.run(context)
        tools.call("write_artifact", {
            "name": "inventory_summary.json",
            "content": {"apps": len(context["inventory"].apps),
                        "sheets": len(context["inventory"].sheets),
                        "quarantined": context["inventory"].quarantined}})
        tools.call("write_artifact", {
            "name": "assessments.json",
            "content": [dataclasses.asdict(a) for a in context["assessments"]]})
        tools.call("write_artifact", {
            "name": "mappings.json",
            "content": [dataclasses.asdict(m) for m in context["mappings"]]})
        summary = {
            "apps": len(context["inventory"].apps),
            "sheets": len(context["inventory"].sheets),
            "migrate": sum(1 for a in context["assessments"]
                           if a.disposition == "migrate"),
            "retire": sum(1 for a in context["assessments"]
                          if a.disposition == "retire"),
            "parity_status": context["parity_report"]["status"],
            "quarantined_sheets": context["parity_report"]["summary"]["quarantined_sheets"],
        }
        if self.config.require_human_approval:
            write_approval_request(output_dir, summary)
            summary["approval"] = "pending"
        context["summary"] = summary
        tools.call("write_artifact", {"name": "run_report.json", "content": summary})
        log.info("run complete: %s", summary)
        return context

    def run_deployment(self, output_dir, artifacts):
        """Run the deployment agent against an existing output dir.
        Raises ApprovalError without an approved record."""
        output_dir = Path(output_dir)
        tools = ToolRegistry(self.kb, output_dir)
        context = {"artifact_dir": output_dir, "artifacts": artifacts}
        return DeploymentAgent(tools, self.config).run(context)
