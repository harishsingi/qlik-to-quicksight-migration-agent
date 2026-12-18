"""CLI: run the migration workflow, record approval, produce the plan.

  python -m qlik_migration_agent                 full demo (run + sample approval + plan)
  python -m qlik_migration_agent run             workflow only; stops at the approval gate
  python -m qlik_migration_agent approve --approver "Name"
  python -m qlik_migration_agent deploy-plan     dry-run plan (needs an approval record)
"""
import argparse
import json
import logging
import sys
from pathlib import Path

from .agents import record_approval
from .config import DEFAULT_CONFIG_PATH, DEFAULT_INVENTORY_PATH, load_config
from .exceptions import ApprovalError, MigrationError
from .orchestrator import MigrationOrchestrator

DEFAULT_OUTPUT = Path("output")


def _orchestrator(args):
    return MigrationOrchestrator(load_config(args.config))


def cmd_run(args):
    context = _orchestrator(args).run(args.inventory, args.output)
    s = context["summary"]
    print(f"apps={s['apps']} sheets={s['sheets']} migrate={s['migrate']} "
          f"retire={s['retire']} parity={s['parity_status']}")
    print(f"artifacts in {args.output}/ (datasets, analyses, mappings, parity_report)")
    if s.get("approval") == "pending":
        print("approval: pending. Nothing is deployable until a human records "
              "approval: approve --approver \"<name>\"")
    return context


def cmd_approve(args):
    record = record_approval(args.output, args.approver, args.decision)
    print(f"approval recorded: {record['decision']} by {record['approver']} "
          f"at {record['decided_at']}")
    return record


def cmd_deploy_plan(args):
    datasets, analyses = {}, {}
    for path in sorted(Path(args.output).glob("dataset-*.json")):
        data = json.loads(path.read_text())
        datasets[data["DataSetId"].removeprefix("ds-")] = data
    for path in sorted(Path(args.output).glob("analysis-*.json")):
        data = json.loads(path.read_text())
        analyses[data["AnalysisId"].removeprefix("an-")] = data
    if not analyses:
        print("no built artifacts found; run the workflow first", file=sys.stderr)
        return 2
    context = _orchestrator(args).run_deployment(
        args.output, {"datasets": datasets, "analyses": analyses})
    plan = context["deploy_plan"]
    print(f"dry-run deploy plan: {len(plan['steps'])} steps "
          f"(approved by {plan['approved_by']}). No AWS calls were made.")
    return 0


def cmd_demo(args):
    context = cmd_run(args)
    print("\n-- human approval gate --")
    print("Without an approval record the deployment agent refuses. "
          "Recording a demo approval from 'demo-reviewer' to show the full flow:")
    record_approval(args.output, "demo-reviewer", "approved")
    args.output = Path(args.output)
    rc = cmd_deploy_plan(args)
    parity = context["parity_report"]
    print(f"\nparity: {parity['status']} "
          f"({parity['summary']['checks']} checks, {parity['summary']['failed']} failed)")
    for mapping in context["mappings"]:
        print(f"\n{mapping.sheet_id}: {mapping.explanation}")
        for item in mapping.unsupported:
            print(f"  unsupported: {item}")
    return rc


def main(argv=None):
    parser = argparse.ArgumentParser(prog="qlik-migration-agent")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    parser.add_argument("--inventory", default=str(DEFAULT_INVENTORY_PATH))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--verbose", action="store_true")
    # The same options are accepted after the subcommand too
    # (default=SUPPRESS so they only override when actually given).
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=argparse.SUPPRESS)
    common.add_argument("--inventory", default=argparse.SUPPRESS)
    common.add_argument("--output", default=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("run", parents=[common])
    sub.add_parser("demo", parents=[common])
    p_approve = sub.add_parser("approve", parents=[common])
    p_approve.add_argument("--approver", required=True)
    p_approve.add_argument("--decision", default="approved",
                           choices=["approved", "rejected"])
    sub.add_parser("deploy-plan", parents=[common])
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s")
    args.output = Path(args.output)
    try:
        if args.command == "run":
            cmd_run(args)
            return 0
        if args.command == "approve":
            cmd_approve(args)
            return 0
        if args.command == "deploy-plan":
            return cmd_deploy_plan(args)
        return cmd_demo(args)
    except (MigrationError, ApprovalError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
