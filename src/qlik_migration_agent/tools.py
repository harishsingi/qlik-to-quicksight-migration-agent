"""MCP-style tool layer.

Agents never touch the filesystem, the knowledge base or the parity
module directly; they call named tools through this registry. Each tool
declares an input schema (required keys) and calls are validated before
they run, in the same spirit as an MCP server's tool list.
"""
import json
import logging
from pathlib import Path

from .exceptions import ToolError
from .knowledge import KnowledgeBase
from .parity import run_parity

log = logging.getLogger(__name__)


class ToolRegistry:
    def __init__(self, kb: KnowledgeBase, artifact_dir):
        self.kb = kb
        self.artifact_dir = Path(artifact_dir)
        self.artifact_dir.mkdir(parents=True, exist_ok=True)
        self._tools = {
            "read_inventory": (
                {"required": ["path"]},
                lambda a: json.loads(Path(a["path"]).read_text())),
            "lookup_kb": (
                {"required": ["kind", "key"]},
                lambda a: self._lookup_kb(a["kind"], a["key"])),
            "write_artifact": (
                {"required": ["name", "content"]},
                lambda a: self._write_artifact(a["name"], a["content"])),
            "run_parity_check": (
                {"required": ["inventory", "assessments", "mappings", "artifacts"]},
                lambda a: run_parity(a["inventory"], a["assessments"],
                                     a["mappings"], a["artifacts"])),
        }

    def list_tools(self):
        return [{"name": name, "input_schema": schema}
                for name, (schema, _) in sorted(self._tools.items())]

    def call(self, name, arguments):
        if name not in self._tools:
            raise ToolError(f"unknown tool: {name}")
        schema, fn = self._tools[name]
        missing = [k for k in schema["required"] if k not in arguments]
        if missing:
            raise ToolError(f"tool {name} missing arguments: {missing}")
        log.debug("tool call %s", name)
        return fn(arguments)

    def _lookup_kb(self, kind, key):
        if kind == "function":
            return self.kb.function(key)
        if kind == "visual":
            return self.kb.visual(key)
        if kind == "set_analysis":
            return self.kb.set_analysis_pattern(key)
        if kind == "limitations":
            return self.kb.limitations()
        raise ToolError(f"unknown kb kind: {kind}")

    def _write_artifact(self, name, content):
        if "/" in name or ".." in name:
            raise ToolError(f"artifact name must be a plain file name: {name}")
        path = self.artifact_dir / name
        path.write_text(json.dumps(content, indent=2, default=str))
        log.info("artifact written: %s", path)
        return str(path)
