# Qlik to QuickSight Migration Agent

An AI multi-agent system that migrates BI dashboards from Qlik Sense
to Amazon QuickSight: inventory, assessment, knowledge-base-driven
mapping, build, parity validation, a human approval gate, and a
dry-run deployment plan. The entire agent workflow is in this repo as
working code, not just documents.

Built from hands-on BI migration work leading a Tableau/Qlik to
QuickSight migration, where the hard part was never redrawing a chart:
it was knowing which dashboards were worth rebuilding, what would not
translate, and how to prove the rebuilt dashboards matched the legacy
ones before anyone cut over.

## The agent workflow

```
Qlik inventory (JSON)
  -> Inventory agent     apps, sheets, visuals, expressions, connections;
                         malformed sheets quarantined with reasons
  -> Assessment agent    complexity score + retire/migrate per sheet
  -> Mapping agent       Qlik -> QuickSight via the knowledge base:
                         set analysis to calculated fields, visuals to
                         QuickSight visuals, unsupported named, never guessed
  -> Build agent         QuickSight dataset + analysis definitions (JSON)
  -> Validation agent    parity: counts, field coverage, expression
                         coverage; failures quarantined with reasons
  -> Approval gate       nothing is deployable until a human approval
                         record exists
  -> Deployment agent    dry-run plan of the QuickSight API calls
```

Agents talk to the outside world only through an MCP-style tool
registry (`read_inventory`, `lookup_kb`, `write_artifact`,
`run_parity_check`), and the LLM is used for exactly one job: writing
the plain-English explanation of each sheet's mapping. Every conversion
decision is deterministic and comes from the knowledge base.

## The knowledge base

`kb/` is structured data, read by the mapping agent at runtime:

- `expression_functions.json`: Qlik functions mapped to QuickSight
  equivalents, each marked direct, template, or unsupported.
- `visual_mappings.json`: Qlik visual types to QuickSight visual
  types; extensions and containers are named unsupported.
- `set_analysis_patterns.json`: set analysis patterns (current
  selection, `{$<Year={2025}>}` field filters, exclusions, multi-value,
  full set, bookmarks, alternate states) and their QuickSight approach.
  A field filter becomes a conditional aggregation, for example
  `Sum({$<Year={2025}>} Sales)` -> `sumIf({Sales}, {Year} = 2025)`.
- `limitations.json`: Aggr(), alternate states, custom extensions,
  load-script functions and more, each with the reason and a workaround.

## AWS workflow

The intended AWS shape is defined, machine-readably, in `aws/`:

- S3 for the knowledge base, inventory inputs and run artifacts.
- One Lambda-style entry point per agent
  (`src/qlik_migration_agent/aws_handlers.py`).
- A Step Functions state machine (`aws/state_machine.json`)
  orchestrating the agents, with parity as a Choice state and the
  approval gate as a `waitForTaskToken` manual approval.
- CloudWatch logging for agents and the state machine.
- An LLM client interface (`llm.py`) shaped for Amazon Bedrock, with
  a deterministic local implementation used by default and in tests.
- A SAM template (`aws/template.yaml`) tying it together.

See `docs/aws-workflow.md` for the full local-vs-AWS table.

## Quick start

```bash
pip install -e .
python -m qlik_migration_agent            # full demo on the synthetic sample
python -m qlik_migration_agent run        # workflow only, stops at the approval gate
python -m qlik_migration_agent approve --approver "Your Name"
python -m qlik_migration_agent deploy-plan
pytest -q
```

The demo runs the whole workflow on `examples/qlik_inventory.json`
(two synthetic Qlik apps, four sheets), writes artifacts to `output/`,
shows the approval gate refusing to deploy without a record, records a
demo approval, and produces the dry-run deploy plan. On the sample:
3 sheets migrate, 1 retires, parity passes, and the Product Deep Dive
sheet carries two named unsupported items (a custom extension visual
and an Aggr() expression) instead of a guessed translation.

## Layout

```
kb/                            knowledge base (JSON, read at runtime)
config/agent.json              thresholds, complexity weights, LLM backend
examples/qlik_inventory.json   synthetic Qlik app metadata sample
aws/                           state machine + SAM template (definitions)
docs/                          architecture.md, aws-workflow.md
src/qlik_migration_agent/
  models.py                    typed inventory / mapping model
  knowledge.py                 KB loader
  translator.py                Qlik expression -> QuickSight translation
  llm.py                       LLM interface, deterministic + Bedrock-style
  tools.py                     MCP-style tool registry
  parity.py                    parity checks + quarantine
  agents/                      inventory, assessment, mapping, build,
                               validation, approval gate, deployment
  orchestrator.py              runs the agents in order
  aws_handlers.py              Lambda-style entry points
  cli.py                       run / approve / deploy-plan / demo
tests/                         pytest suite covering each agent + full workflow
```

## What runs locally vs what is a deployment definition

Local and real: the agents, the knowledge base, the translator, the
parity checks, the approval gate, the tool registry, the demo and the
tests. All of it runs offline with the Python standard library only.

Deployment definitions, honestly labelled: the Step Functions state
machine, the SAM template, the Lambda handler wiring and the Bedrock
LLM client. They describe how this code is meant to run on AWS. No AWS
deployment has been made from this repo, no Bedrock model has been
invoked, and the deployment agent produces a dry-run plan only.

## Honesty note

Clean-room portfolio recreation built from real migration experience.
Synthetic data only: the Qlik inventory is a hand-written sample, and
there is no proprietary code, data, or employer information anywhere in
this repo. Qlik Sense, Amazon QuickSight and AWS product names appear
because they are the subject of the migration.
