"""Lambda-style entry points for the AWS deployment shape.

Each handler takes an event dict with S3-style keys (inventory_key,
artifact_prefix) resolved by the deployment's own glue code, and here
with local paths (inventory_path, output_dir) so the exact same
functions run in tests. In AWS these are separate Lambda functions
orchestrated by the Step Functions state machine in aws/; see
docs/aws-workflow.md. Nothing here calls AWS.
"""
import logging
from pathlib import Path

from .agents import (AssessmentAgent, BuildAgent, InventoryAgent,
                     MappingAgent, ValidationAgent)
from .config import DEFAULT_INVENTORY_PATH, load_config
from .knowledge import KnowledgeBase
from .llm import get_llm
from .orchestrator import MigrationOrchestrator
from .tools import ToolRegistry

log = logging.getLogger(__name__)


def _context(event):
    config = load_config(event.get("config_path"))
    kb = KnowledgeBase(config.kb_dir)
    output_dir = Path(event.get("output_dir", "output"))
    tools = ToolRegistry(kb, output_dir)
    return config, kb, tools, {"inventory_path": Path(
        event.get("inventory_path", DEFAULT_INVENTORY_PATH)),
        "artifact_dir": output_dir}


def inventory_handler(event, context=None):
    config, kb, tools, ctx = _context(event)
    return {"sheets": len(InventoryAgent(tools, config).run(ctx)["inventory"].sheets)}


def assessment_handler(event, context=None):
    config, kb, tools, ctx = _context(event)
    ctx = InventoryAgent(tools, config).run(ctx)
    ctx = AssessmentAgent(tools, config).run(ctx)
    return {"assessments": len(ctx["assessments"])}


def mapping_handler(event, context=None):
    config, kb, tools, ctx = _context(event)
    ctx = InventoryAgent(tools, config).run(ctx)
    ctx = AssessmentAgent(tools, config).run(ctx)
    ctx = MappingAgent(tools, config, get_llm(config.llm_backend), kb).run(ctx)
    return {"mappings": len(ctx["mappings"])}


def build_handler(event, context=None):
    config, kb, tools, ctx = _context(event)
    ctx = InventoryAgent(tools, config).run(ctx)
    ctx = AssessmentAgent(tools, config).run(ctx)
    ctx = MappingAgent(tools, config, get_llm(config.llm_backend), kb).run(ctx)
    ctx = BuildAgent(tools, config).run(ctx)
    return {"datasets": len(ctx["artifacts"]["datasets"]),
            "analyses": len(ctx["artifacts"]["analyses"])}


def validation_handler(event, context=None):
    config, kb, tools, ctx = _context(event)
    ctx = InventoryAgent(tools, config).run(ctx)
    ctx = AssessmentAgent(tools, config).run(ctx)
    ctx = MappingAgent(tools, config, get_llm(config.llm_backend), kb).run(ctx)
    ctx = BuildAgent(tools, config).run(ctx)
    ctx = ValidationAgent(tools, config).run(ctx)
    return {"parity_status": ctx["parity_report"]["status"]}


def orchestrator_handler(event, context=None):
    """Single-entry handler matching the local CLI run."""
    config = load_config(event.get("config_path"))
    result = MigrationOrchestrator(config).run(
        event.get("inventory_path", DEFAULT_INVENTORY_PATH),
        event.get("output_dir", "output"))
    return result["summary"]
