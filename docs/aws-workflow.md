# AWS workflow

This document describes the intended AWS shape of the system. **It is
a deployment definition, not a deployment**: nothing in this repo has
been deployed to AWS, no Bedrock model has been invoked, and no
QuickSight resources exist. The local run is the real, working thing;
the AWS files show how the same code is meant to run there.

## Shape

```
S3: input/            Qlik inventory exports (JSON) land here
S3: kb/               the knowledge base files, versioned with the bucket
        |
Step Functions        aws/state_machine.json orchestrates the agents:
  Inventory -> Assessment -> Mapping -> Build -> Validation
        -> Choice on parity status -> ApprovalGate (waitForTaskToken)
        -> Deployment (dry-run plan)
        |
Lambda                one function per agent, handlers in
                      src/qlik_migration_agent/aws_handlers.py
S3: runs/<execution>/ datasets, analyses, mappings, parity report,
                      approval record, deploy plan
CloudWatch Logs       structured agent logs, one stream per function;
                      state machine logging at ALL level
Amazon Bedrock        the mapping agent's explanation step, through the
                      LLM client interface (llm.py); IAM allows
                      bedrock:InvokeModel on the mapping function only
Amazon QuickSight     the deploy plan names CreateDataSet,
                      CreateAnalysis and CreateDashboard calls in
                      order. Executing them is a separate, approved
                      step outside this system.
```

## What runs locally vs what is a definition

| Piece | Local (this repo) | AWS (definition only) |
|---|---|---|
| Agents | Python classes, run by the orchestrator or CLI | Same code behind Lambda handlers |
| Orchestration | `MigrationOrchestrator` runs agents in order | Step Functions state machine (`aws/state_machine.json`) |
| Knowledge base | `kb/` JSON files on disk | Same files in S3 under `kb/`, bucket versioning on |
| Artifacts | `output/` folder | S3 under `runs/<execution>/` |
| LLM | `DeterministicLLM`, offline, default and used in tests | `BedrockLLMClient` interface; raises locally, wired to Bedrock InvokeModel at deploy time |
| Approval | `approval_record.json` written by the CLI on a human's instruction | Step Functions `waitForTaskToken` manual approval state |
| Deployment | Dry-run plan JSON | Same plan; real QuickSight calls are a separate approved step |
| Infrastructure | n/a | `aws/template.yaml` (SAM), placeholders, never deployed from here |

## Why the approval gate is a state, not a checkbox

In the state machine the approval gate is a
`lambda:invoke.waitForTaskToken` task: the execution pauses, a human
receives the parity report and the mapping explanations, and the
execution only continues when someone returns the token with an
approved decision and their name. Locally the same rule is enforced by
`agents/approval.py`: the deployment agent raises `ApprovalError`
unless an approved record exists. Both shapes make "nobody approved
this" a hard stop rather than a process hope.
