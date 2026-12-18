"""LLM client interface (Bedrock-style) with a deterministic local fallback.

The agents use the LLM for one job only: writing the plain-English
explanation of a sheet's mapping decisions. Every conversion decision
itself is deterministic and comes from the knowledge base, so the whole
system runs and is tested offline with DeterministicLLM.

BedrockLLMClient documents the intended AWS shape (Amazon Bedrock
InvokeModel) and is a deployment definition: it is never configured in
this repo and raises LLMUnavailableError if called, rather than
pretending a live Bedrock call happened.
"""
import hashlib
import json
import logging

from .exceptions import LLMUnavailableError

log = logging.getLogger(__name__)


class LLMClient:
    """Interface every backend implements."""

    model = "base"

    def complete(self, prompt: str) -> dict:
        raise NotImplementedError


class DeterministicLLM(LLMClient):
    """Offline, deterministic stand-in used by default and in tests."""

    model = "deterministic-local-v1"

    def complete(self, prompt: str) -> dict:
        data = json.loads(prompt)
        lines = [
            f"Sheet '{data['sheet']}' in app '{data['app']}': "
            f"{data['visuals_mapped']} of {data['visuals_total']} visuals mapped to QuickSight, "
            f"{data['expressions_translated']} of {data['expressions_total']} expressions translated."
        ]
        if data.get("unsupported"):
            lines.append(
                "Named as unsupported, not guessed: " + "; ".join(data["unsupported"]) + ". "
                "Each needs a redesign decision from the sheet owner before cutover.")
        if data.get("partial"):
            lines.append(
                "Partial translations to review: " + "; ".join(data["partial"]) + ".")
        if not data.get("unsupported") and not data.get("partial"):
            lines.append("Everything on this sheet has a direct QuickSight equivalent.")
        return {"text": " ".join(lines), "model": self.model,
                "prompt_hash": prompt_hash(prompt)}


class BedrockLLMClient(LLMClient):
    """Deployment definition for Amazon Bedrock. Not configured here.

    In the AWS deployment (see docs/aws-workflow.md) this client calls
    Bedrock InvokeModel with the configured model id and the same prompt
    contract as DeterministicLLM. Locally it refuses, honestly.
    """

    def __init__(self, model_id="anthropic.claude-3-sonnet", region="us-east-1"):
        self.model = model_id
        self.region = region

    def complete(self, prompt: str) -> dict:
        raise LLMUnavailableError(
            "BedrockLLMClient is a deployment definition only: no AWS "
            "credentials or live Bedrock endpoint are configured in this "
            "repo. Use the deterministic backend (llm_backend="
            "'deterministic') for local runs.")


def build_explanation_prompt(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True)


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode()).hexdigest()


def get_llm(backend: str) -> LLMClient:
    if backend == "deterministic":
        return DeterministicLLM()
    if backend == "bedrock":
        return BedrockLLMClient()
    raise LLMUnavailableError(f"unknown llm_backend: {backend}")
