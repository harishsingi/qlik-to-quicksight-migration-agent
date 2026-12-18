import json

import pytest

from qlik_migration_agent.agents import (AssessmentAgent, BuildAgent,
                                         InventoryAgent, MappingAgent,
                                         ValidationAgent)
from qlik_migration_agent.config import DEFAULT_INVENTORY_PATH, load_config
from qlik_migration_agent.exceptions import InventoryError, ToolError
from qlik_migration_agent.knowledge import KnowledgeBase
from qlik_migration_agent.llm import DeterministicLLM
from qlik_migration_agent.config import DEFAULT_KB_DIR
from qlik_migration_agent.tools import ToolRegistry


@pytest.fixture()
def rig(tmp_path):
    config = load_config()
    kb = KnowledgeBase(DEFAULT_KB_DIR)
    tools = ToolRegistry(kb, tmp_path / "out")
    return config, kb, tools


def _inventory(rig, path=DEFAULT_INVENTORY_PATH):
    config, kb, tools = rig
    return InventoryAgent(tools, config).run({"inventory_path": path})


def test_inventory_agent_parses_sample(rig):
    context = _inventory(rig)
    inventory = context["inventory"]
    assert len(inventory.apps) == 2
    assert len(inventory.sheets) == 4
    assert inventory.quarantined == []


def test_inventory_agent_quarantines_bad_sheet(rig, tmp_path):
    config, kb, tools = rig
    bad = {"apps": [{"id": "a1", "name": "A", "fields": ["X"], "sheets": [
        {"id": "s-ok", "name": "OK", "visuals": [{"id": "v1", "type": "table"}]},
        {"id": "s-bad", "name": "No visuals", "visuals": []},
        {"name": "missing id", "visuals": [{"id": "v2", "type": "table"}]},
    ]}]}
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad))
    context = InventoryAgent(tools, config).run({"inventory_path": path})
    assert len(context["inventory"].sheets) == 1
    assert len(context["inventory"].quarantined) == 2


def test_inventory_agent_rejects_malformed_top_level(rig, tmp_path):
    config, kb, tools = rig
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"nope": []}))
    with pytest.raises(InventoryError):
        InventoryAgent(tools, config).run({"inventory_path": path})


def test_assessment_retires_low_usage_sheet(rig):
    config, kb, tools = rig
    context = AssessmentAgent(tools, config).run(_inventory(rig))
    by_id = {a.sheet_id: a for a in context["assessments"]}
    assert by_id["sheet-sales-scratch"].disposition == "retire"
    assert by_id["sheet-sales-overview"].disposition == "migrate"
    assert by_id["sheet-sales-deepdive"].counts["unsupported"] == 2
    assert by_id["sheet-sales-overview"].score > by_id["sheet-sales-scratch"].score


def test_mapping_agent_maps_and_names_unsupported(rig):
    config, kb, tools = rig
    context = _inventory(rig)
    context = AssessmentAgent(tools, config).run(context)
    context = MappingAgent(tools, config, DeterministicLLM(), kb).run(context)
    by_id = {m.sheet_id: m for m in context["mappings"]}
    assert set(by_id) == {"sheet-sales-overview", "sheet-sales-deepdive",
                          "sheet-ops-overview"}
    overview = by_id["sheet-sales-overview"]
    assert all(v.status == "mapped" for v in overview.visuals)
    assert any(e.translated == "sumIf({Sales}, {Year} = 2025)"
               for e in overview.expressions)
    deep = by_id["sheet-sales-deepdive"]
    assert len(deep.unsupported) == 2
    assert any("extension" in item for item in deep.unsupported)
    assert any("Aggr" in item for item in deep.unsupported)
    assert "Product Deep Dive" in deep.explanation


def test_build_and_validation_agents_pass_parity(rig):
    config, kb, tools = rig
    context = _inventory(rig)
    context = AssessmentAgent(tools, config).run(context)
    context = MappingAgent(tools, config, DeterministicLLM(), kb).run(context)
    context = BuildAgent(tools, config).run(context)
    assert len(context["artifacts"]["datasets"]) == 2
    assert len(context["artifacts"]["analyses"]) == 3
    deep = context["artifacts"]["analyses"]["sheet-sales-deepdive"]
    assert len(deep["visuals"]) == 2  # extension visual excluded, named in unsupported_items
    assert len(deep["unsupported_items"]) == 2
    context = ValidationAgent(tools, config).run(context)
    assert context["parity_report"]["status"] == "pass"
    assert context["parity_report"]["summary"]["failed"] == 0


def test_tools_registry_validates_calls(rig):
    config, kb, tools = rig
    names = {t["name"] for t in tools.list_tools()}
    assert names == {"read_inventory", "lookup_kb", "write_artifact", "run_parity_check"}
    with pytest.raises(ToolError):
        tools.call("no_such_tool", {})
    with pytest.raises(ToolError):
        tools.call("lookup_kb", {"kind": "visual"})  # missing key argument
    assert tools.call("lookup_kb", {"kind": "visual", "key": "kpi"})["quicksight"] == "KPIVisual"
