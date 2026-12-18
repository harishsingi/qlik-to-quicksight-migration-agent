# Architecture

## The problem

Migrating BI dashboards from Qlik Sense to Amazon QuickSight fails in
predictable places: nobody knows which sheets are worth rebuilding,
Qlik set analysis and functions like Aggr() have no direct QuickSight
equivalent, and "the numbers look right" is not proof the rebuilt
dashboard matches the legacy one. This system treats the migration as
an agent workflow with deterministic decisions, a knowledge base, a
parity proof, and a human gate, instead of a pile of manual redraws.

## The agent workflow, step by step

```
Qlik inventory (JSON)
  -> 1. Inventory agent    parse apps/sheets/visuals/expressions;
                           malformed sheets quarantined with reasons
  -> 2. Assessment agent   complexity score per sheet (visuals,
                           expressions, set analysis, unsupported
                           constructs, connections) + retire/migrate
  -> 3. Mapping agent      KB-driven conversion: visuals, expression
                           functions, set analysis; unsupported named
                           with the KB reason; LLM writes the
                           plain-English explanation only
  -> 4. Build agent        QuickSight dataset + analysis definitions
                           as JSON artifacts
  -> 5. Validation agent   parity: analysis count, visual count,
                           expression coverage, field coverage;
                           failures quarantined with reasons
  -> 6. Approval gate      approval_request.json written; nothing is
                           deployable until approval_record.json exists
  -> 7. Deployment agent   dry-run plan of the QuickSight API calls,
                           in order; no AWS calls are made
```

Every agent call goes through the MCP-style tool registry
(`tools.py`): `read_inventory`, `lookup_kb`, `write_artifact`,
`run_parity_check`. Agents hold no direct filesystem or KB access, so
the same agents can sit behind real MCP or Lambda transports unchanged.

## Design choices

- **Deterministic decisions, LLM explanations.** Conversion decisions
  come from the knowledge base and are identical on every run. The LLM
  never decides a mapping; it explains one. That is what makes the
  output auditable and the tests meaningful.
- **Unsupported means named, not guessed.** A construct with no
  QuickSight equivalent (Aggr, alternate states, custom extensions,
  load-script functions) is listed on the sheet with the KB reason and
  a workaround. A wrong silent translation is worse than an honest gap.
- **Retire is a valid outcome.** Low-usage, non-critical sheets are
  retired by the assessment agent instead of being rebuilt by default.
- **Parity before people.** The validation agent proves the build
  reconciles with the source (counts, coverage) before a human is
  asked to approve anything.
- **Approval is a record, not a flag.** Deployment refuses without an
  approval record naming a person and a decision. Rejection blocks too.

## The knowledge base

`kb/` holds four JSON files, read at runtime by the mapping agent:

- `expression_functions.json` - Qlik functions to QuickSight
  equivalents, each marked direct, template or unsupported.
- `visual_mappings.json` - Qlik visual types to QuickSight visual
  types, with the unsupported ones (extensions, containers) named.
- `set_analysis_patterns.json` - the set analysis patterns (current
  selection, field=value, exclusion, multi-value, full set, bookmark,
  alternate state) and their QuickSight approach.
- `limitations.json` - known gaps with reasons and workarounds.

Change a KB file and the next run's mappings change; there are tests
that edit a KB copy and assert the behaviour follows.
