import json
from pathlib import Path

import pytest

from qlik_migration_agent.agents import (DeploymentAgent, load_approval,
                                         record_approval)
from qlik_migration_agent.aws_handlers import orchestrator_handler
from qlik_migration_agent.config import (DEFAULT_CONFIG_PATH,
                                         DEFAULT_INVENTORY_PATH, load_config)
from qlik_migration_agent.exceptions import ApprovalError, LLMUnavailableError
from qlik_migration_agent.llm import BedrockLLMClient, DeterministicLLM
from qlik_migration_agent.orchestrator import MigrationOrchestrator
from qlik_migration_agent.tools import ToolRegistry
from qlik_migration_agent.knowledge import KnowledgeBase
from qlik_migration_agent.config import DEFAULT_KB_DIR


@pytest.fixture()
def run(tmp_path):
    orchestrator = MigrationOrchestrator(load_config(DEFAULT_CONFIG_PATH))
    out = tmp_path / "output"
    context = orchestrator.run(DEFAULT_INVENTORY_PATH, out)
    return orchestrator, out, context


def test_full_workflow(run):
    orchestrator, out, context = run
    summary = context["summary"]
    assert summary == {**summary, "apps": 2, "sheets": 4, "migrate": 3,
                       "retire": 1, "parity_status": "pass",
                       "quarantined_sheets": [], "approval": "pending"}
    for name in ("inventory_summary.json", "assessments.json", "mappings.json",
                 "parity_report.json", "approval_request.json", "run_report.json",
                 "dataset-app-sales.json", "analysis-sheet-sales-overview.json"):
        assert (out / name).exists(), name
    assert load_approval(out) is None


def test_deployment_refused_without_approval(run):
    orchestrator, out, context = run
    with pytest.raises(ApprovalError):
        orchestrator.run_deployment(out, context["artifacts"])


def test_deployment_rejected_approval_blocks(run):
    orchestrator, out, context = run
    record_approval(out, "reviewer-one", "rejected")
    with pytest.raises(ApprovalError):
        orchestrator.run_deployment(out, context["artifacts"])


def test_deployment_plan_after_approval(run):
    orchestrator, out, context = run
    record_approval(out, "reviewer-one", "approved")
    result = orchestrator.run_deployment(out, context["artifacts"])
    plan = result["deploy_plan"]
    assert plan["status"] == "dry_run_plan"
    assert plan["approved_by"] == "reviewer-one"
    assert all(step["dry_run"] is True for step in plan["steps"])
    actions = [step["action"] for step in plan["steps"]]
    assert actions.count("CreateDataSet") == 2
    assert actions.count("CreateAnalysis") == 3
    assert (out / "deploy_plan.json").exists()


def test_approval_requires_a_name(tmp_path):
    with pytest.raises(ApprovalError):
        record_approval(tmp_path, "  ", "approved")
    with pytest.raises(ApprovalError):
        record_approval(tmp_path, "reviewer", "maybe")


def test_deployment_agent_direct(tmp_path):
    config = load_config()
    kb = KnowledgeBase(DEFAULT_KB_DIR)
    tools = ToolRegistry(kb, tmp_path)
    agent = DeploymentAgent(tools, config)
    context = {"artifact_dir": tmp_path,
               "artifacts": {"datasets": {}, "analyses": {}}}
    with pytest.raises(ApprovalError):
        agent.run(context)


def test_bedrock_client_is_honest_definition():
    with pytest.raises(LLMUnavailableError):
        BedrockLLMClient().complete("{}")
    result = DeterministicLLM().complete(json.dumps(
        {"app": "A", "sheet": "S", "visuals_mapped": 1, "visuals_total": 1,
         "expressions_translated": 2, "expressions_total": 2,
         "unsupported": [], "partial": []}))
    assert result["model"] == "deterministic-local-v1"
    assert "S" in result["text"]


def test_lambda_style_handler(tmp_path):
    summary = orchestrator_handler(
        {"config_path": str(DEFAULT_CONFIG_PATH),
         "inventory_path": str(DEFAULT_INVENTORY_PATH),
         "output_dir": str(tmp_path / "handler-out")})
    assert summary["migrate"] == 3
    assert summary["parity_status"] == "pass"


def test_state_machine_definition_is_valid():
    root = Path(__file__).resolve().parents[1]
    machine = json.loads((root / "aws" / "state_machine.json").read_text())
    states = machine["States"]
    for name in ("InventoryAgent", "AssessmentAgent", "MappingAgent",
                 "BuildAgent", "ValidationAgent", "ApprovalGate",
                 "DeploymentAgent"):
        assert name in states
    assert "waitForTaskToken" in states["ApprovalGate"]["Resource"]
