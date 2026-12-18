import json
import shutil

import pytest

from qlik_migration_agent.config import DEFAULT_KB_DIR, load_config
from qlik_migration_agent.exceptions import KnowledgeBaseError
from qlik_migration_agent.knowledge import KnowledgeBase
from qlik_migration_agent.translator import translate_expression

FIELDS = ["Sales", "Target", "Year", "Region", "OrderId", "UnitPrice", "Priority", "TicketId"]


@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase(DEFAULT_KB_DIR)


def test_kb_loads_all_files(kb):
    assert kb.function("Sum")["quicksight"] == "sum"
    assert kb.visual("barchart")["quicksight"] == "BarChartVisual"
    assert kb.set_analysis_pattern("field_equals_value")["status"] == "supported"
    assert any(item["construct"].startswith("Aggr") for item in kb.limitations())


def test_kb_missing_file_raises(tmp_path):
    with pytest.raises(KnowledgeBaseError):
        KnowledgeBase(tmp_path)


def test_kb_drives_behaviour(tmp_path):
    """Editing a KB copy changes the mapping: nothing is hardcoded."""
    kb_dir = tmp_path / "kb"
    shutil.copytree(DEFAULT_KB_DIR, kb_dir)
    path = kb_dir / "visual_mappings.json"
    data = json.loads(path.read_text())
    for entry in data["visuals"]:
        if entry["qlik"] == "barchart":
            entry["supported"] = False
            entry["quicksight"] = None
    path.write_text(json.dumps(data))
    edited = KnowledgeBase(kb_dir)
    assert edited.visual("barchart")["supported"] is False


def test_translate_plain_aggregation(kb):
    result = translate_expression("Sum(Sales)", kb, FIELDS)
    assert result.status == "translated"
    assert result.translated == "sum({Sales})"


def test_translate_set_analysis_field_filter(kb):
    result = translate_expression("Sum({$<Year={2025}>} Sales)", kb, FIELDS)
    assert result.status == "translated"
    assert result.translated == "sumIf({Sales}, {Year} = 2025)"


def test_translate_set_analysis_exclusion(kb):
    result = translate_expression("Sum({$<Region-={'West'}>} Sales)", kb, FIELDS)
    assert result.status == "translated"
    assert result.translated == "sumIf({Sales}, {Region} <> 'West')"


def test_translate_count_distinct(kb):
    result = translate_expression("Count(DISTINCT OrderId)", kb, FIELDS)
    assert result.status == "translated"
    assert result.translated == "distinct_count({OrderId})"


def test_translate_if_becomes_ifelse(kb):
    result = translate_expression("If(Priority='High', Count(TicketId), 0)", kb, FIELDS)
    assert result.status == "translated"
    assert result.translated == "ifelse({Priority}='High', count({TicketId}), 0)"


def test_translate_aggr_is_named_unsupported(kb):
    result = translate_expression("Aggr(Sum(Sales), Region)", kb, FIELDS)
    assert result.status == "unsupported"
    assert result.translated is None
    assert "Aggr" in result.notes[0]


def test_translate_unknown_function_is_not_guessed(kb):
    result = translate_expression("Frobnicate(Sales)", kb, FIELDS)
    assert result.status == "unsupported"
    assert "no knowledge base entry" in result.notes[0]


def test_translate_full_set_is_partial(kb):
    result = translate_expression("Sum({1} Sales)", kb, FIELDS)
    assert result.status == "partial"
    assert result.translated == "sum({Sales})"


def test_config_defaults_and_bands():
    config = load_config()
    assert config.band_for(10) == "low"
    assert config.band_for(50) == "medium"
    assert config.band_for(90) == "high"
    assert config.require_human_approval is True
    assert config.deploy_dry_run_only is True
