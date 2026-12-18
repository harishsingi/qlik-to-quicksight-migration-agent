"""Human approval gate.

Nothing in this system is deployable until an approval record exists on
disk. The orchestrator writes an approval request at the end of a run;
a human (or the CLI `approve` command, acting on a human's instruction)
records the decision; the deployment agent checks for the record and
refuses without it.
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from ..exceptions import ApprovalError

log = logging.getLogger(__name__)

REQUEST_NAME = "approval_request.json"
RECORD_NAME = "approval_record.json"


def write_approval_request(artifact_dir, summary):
    path = Path(artifact_dir) / REQUEST_NAME
    path.write_text(json.dumps(
        {"requested_at": datetime.now(timezone.utc).isoformat(),
         "status": "pending", "run_summary": summary}, indent=2))
    log.info("approval request written: %s", path)
    return path


def record_approval(artifact_dir, approver, decision="approved"):
    if decision not in ("approved", "rejected"):
        raise ApprovalError(f"decision must be 'approved' or 'rejected', got {decision!r}")
    if not approver or not approver.strip():
        raise ApprovalError("an approver name is required; anonymous approval is not a record")
    record = {"approver": approver, "decision": decision,
              "decided_at": datetime.now(timezone.utc).isoformat()}
    path = Path(artifact_dir) / RECORD_NAME
    path.write_text(json.dumps(record, indent=2))
    log.info("approval recorded by %s: %s", approver, decision)
    return record


def load_approval(artifact_dir):
    path = Path(artifact_dir) / RECORD_NAME
    if not path.exists():
        return None
    return json.loads(path.read_text())


def require_approval(artifact_dir):
    record = load_approval(artifact_dir)
    if record is None:
        raise ApprovalError(
            "no approval record found; the deployment agent will not run. "
            "Record a human decision first (CLI: approve --approver <name>).")
    if record.get("decision") != "approved":
        raise ApprovalError(
            f"approval record exists but the decision is {record.get('decision')!r} "
            f"by {record.get('approver')!r}; deployment is blocked")
    return record
