"""Qlik expression -> QuickSight calculated field translation.

Rules, all driven by the knowledge base:
- Set analysis is extracted first. Field=value modifiers on the current
  selection set ({$<...>}) become a conditional aggregation
  (sumIf / avgIf / countIf style). The full set ({1}) and bookmark or
  alternate-state sets are named partial/unsupported per the KB, never
  silently dropped.
- Functions with a KB kind of "direct" are name-swapped; "template"
  functions are generated from their KB template (status partial);
  "unsupported" functions and unknown functions stop the translation and
  are named, with the KB reason.
- Known dataset fields are wrapped in QuickSight {Field} syntax.
"""
import logging
import re

from .models import ExpressionMapping

log = logging.getLogger(__name__)

SET_RE = re.compile(r"\{(\$|1|[A-Za-z][\w]*)(?:<([^>]*)>)?\}")
MODIFIER_RE = re.compile(r"(\w+)\s*(-?=)\s*\{([^}]*)\}")
FUNCTION_CALL_RE = re.compile(r"([A-Za-z_][\w]*)\s*\(")
CONDITIONAL = {"sum": "sumIf", "avg": "avgIf", "min": "minIf", "max": "maxIf",
               "count": "countIf", "distinct_count": "distinctCountIf"}


def _split_values(raw):
    return [v.strip().strip("'").strip('"') for v in raw.split(",") if v.strip()]


def _quote(value):
    return value if re.fullmatch(r"-?\d+(\.\d+)?", value) else f"'{value}'"


def _conditions(modifiers):
    """Parse 'Year={2025}, Region-={West}' into QuickSight conditions."""
    conds = []
    for field, op, raw in MODIFIER_RE.findall(modifiers or ""):
        values = _split_values(raw)
        if not values:
            continue
        if op == "-=":
            conds.append(f"{{{field}}} <> {_quote(values[0])}")
        elif len(values) == 1:
            conds.append(f"{{{field}}} = {_quote(values[0])}")
        else:
            listed = ", ".join(_quote(v) for v in values)
            conds.append(f"in({{{field}}}, [{listed}])")
    return conds


def _wrap_fields(expr, fields):
    for name in sorted(fields, key=len, reverse=True):
        expr = re.sub(rf"(?<!\{{)\b{re.escape(name)}\b(?!\}})", "{" + name + "}", expr)
    return expr


def translate_expression(source, kb, fields):
    """Translate one Qlik expression. Returns an ExpressionMapping."""
    notes = []
    expr = source.strip()

    # 1. Unsupported or unknown functions stop the translation, named.
    for name in FUNCTION_CALL_RE.findall(expr):
        entry = kb.function(name)
        if entry is None:
            if name.lower() == "distinct":
                continue
            return ExpressionMapping(source, None, "unsupported",
                                     [f"function {name}() has no knowledge base entry; "
                                      "not guessed, flagged for manual review"])
        if entry["kind"] == "unsupported":
            return ExpressionMapping(source, None, "unsupported",
                                     [f"{name}(): {entry['notes']}"])

    status = "translated"

    # 2. Set analysis.
    conditions = []
    match = SET_RE.search(expr)
    if match:
        set_id, modifiers = match.group(1), match.group(2)
        if set_id == "1":
            status = "partial"
            notes.append("full set {1} ignores selections; QuickSight cannot do that "
                         "inside one calculated field (KB pattern: full_set)")
        elif set_id == "$":
            conditions = _conditions(modifiers)
            if conditions:
                notes.append("set analysis modifiers became a conditional aggregation "
                             "(KB pattern: field_equals_value / field_exclusion)")
        else:
            return ExpressionMapping(source, None, "unsupported",
                                     [f"set '{set_id}' is a bookmark or alternate state; "
                                      "no QuickSight equivalent (KB: set_analysis_patterns)"])
        expr = SET_RE.sub("", expr, count=1).strip()
        expr = re.sub(r"\(\s+", "(", expr)
        expr = re.sub(r"\s+\)", ")", expr)

    # 3. Count(DISTINCT x) is its own QuickSight function.
    expr = re.sub(r"(?i)\bCount\s*\(\s*DISTINCT\s+", "distinct_count(", expr)

    # 4. Template functions (single argument) from the KB.
    for entry in kb.functions():
        if entry["kind"] != "template":
            continue
        pattern = re.compile(rf"\b{entry['qlik']}\s*\(\s*([\w]+)\s*\)", re.IGNORECASE)
        if pattern.search(expr):
            expr = pattern.sub(entry["quicksight"].replace("{field}", r"{\1}"), expr)
            status = "partial"
            notes.append(f"{entry['qlik']}(): {entry['notes']}")

    # 5. Direct function name swaps from the KB.
    for entry in kb.functions():
        if entry["kind"] != "direct":
            continue
        expr = re.sub(rf"\b{entry['qlik']}\s*\(", f"{entry['quicksight']}(",
                      expr, flags=re.IGNORECASE)

    # 6. Wrap known fields in {Field} syntax.
    expr = _wrap_fields(expr, fields)

    # 7. A scoped aggregation becomes a conditional aggregation.
    if conditions:
        agg = re.match(r"^(\w+)\((.*)\)$", expr, re.DOTALL)
        if agg and agg.group(1) in CONDITIONAL:
            expr = f"{CONDITIONAL[agg.group(1)]}({agg.group(2)}, {' AND '.join(conditions)})"
        else:
            status = "partial"
            notes.append("set modifiers found on a non-aggregation expression; "
                         "conditions recorded but not applied automatically")

    log.debug("translated %r -> %r (%s)", source, expr, status)
    return ExpressionMapping(source, expr, status, notes)
