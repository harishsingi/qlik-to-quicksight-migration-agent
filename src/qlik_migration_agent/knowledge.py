"""The migration knowledge base: structured JSON files under kb/.

The mapping agent reads these files at runtime on every lookup. Nothing
about Qlik -> QuickSight conversion is hardcoded in the agents; change a
KB file and the mapping behaviour changes.
"""
import json
import logging
from pathlib import Path

from .exceptions import KnowledgeBaseError

log = logging.getLogger(__name__)

FILES = {
    "functions": "expression_functions.json",
    "visuals": "visual_mappings.json",
    "set_analysis": "set_analysis_patterns.json",
    "limitations": "limitations.json",
}


class KnowledgeBase:
    def __init__(self, kb_dir):
        self.kb_dir = Path(kb_dir)
        self._data = {}
        for kind, filename in FILES.items():
            path = self.kb_dir / filename
            if not path.exists():
                raise KnowledgeBaseError(f"knowledge base file missing: {path}")
            try:
                self._data[kind] = json.loads(path.read_text())
            except json.JSONDecodeError as exc:
                raise KnowledgeBaseError(f"knowledge base file is not valid JSON: {path}: {exc}") from exc
        log.info("knowledge base loaded from %s (%d files)", self.kb_dir, len(self._data))
        self._functions = {f["qlik"].lower(): f for f in self._data["functions"]["functions"]}
        self._visuals = {v["qlik"].lower(): v for v in self._data["visuals"]["visuals"]}

    def function(self, name):
        """KB entry for a Qlik expression function, or None."""
        return self._functions.get(name.lower())

    def functions(self):
        return list(self._functions.values())

    def visual(self, visual_type):
        """KB entry for a Qlik visual type, or None."""
        return self._visuals.get(visual_type.lower())

    def set_analysis_pattern(self, name):
        for pattern in self._data["set_analysis"]["patterns"]:
            if pattern["name"] == name:
                return pattern
        return None

    def set_analysis_patterns(self):
        return list(self._data["set_analysis"]["patterns"])

    def limitations(self):
        return list(self._data["limitations"]["limitations"])

    def limitation_for_function(self, name):
        entry = self.function(name)
        if entry and entry.get("kind") == "unsupported":
            return entry
        return None
