"""Custom exceptions for the migration agent system."""


class MigrationError(Exception):
    """Base error for every agent in the system."""


class InventoryError(MigrationError):
    """The Qlik inventory input is missing or malformed."""


class KnowledgeBaseError(MigrationError):
    """A knowledge base file is missing or malformed."""


class ToolError(MigrationError):
    """An MCP-style tool call was invalid or failed."""


class ParityError(MigrationError):
    """Parity validation could not run (as opposed to parity failing)."""


class ApprovalError(MigrationError):
    """A deploy step was attempted without a human approval record."""


class LLMUnavailableError(MigrationError):
    """The configured LLM backend cannot run in this environment."""
