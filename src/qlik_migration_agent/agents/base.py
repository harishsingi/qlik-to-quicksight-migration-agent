"""Base class for every agent: a name, the tool registry, config, a logger."""
import logging


class BaseAgent:
    name = "base"

    def __init__(self, tools, config):
        self.tools = tools
        self.config = config
        self.log = logging.getLogger(f"qlik_migration_agent.{self.name}")

    def run(self, context: dict) -> dict:
        raise NotImplementedError
