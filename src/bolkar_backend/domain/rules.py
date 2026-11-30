"""Deterministic eligibility engine. No AI here: same data in, same findings out."""

from datetime import date
from typing import Any

from ..language import phrases
from . import places
from .models import Application, Bucket, Discrepancy, Finding, LocalText, Rule, RuleOp, Scheme, Severity


def evaluate(scheme: Scheme, application: Application, today: date | None = None) -> list[Finding]:
    today = today or date.today()
    findings = [_missing_document(scheme, d.id) for d in scheme.documents if d.id not in application.documents]
    for rule in scheme.rules:
        document = fact_document(rule.fact)
        if document and document not in application.documents:
            continue  # already reported as a missing document
        actual = read_fact(rule.fact, application)
        if not _passes(rule, actual, today):
            findings.append(_rule_finding(scheme, rule, actual))
    return findings + [_mismatch(scheme, d) for d in application.discrepancies if d.chosen == "spoken"]


def bucket_for(findings: list[Finding]) -> Bucket:
    severities = {f.severity for f in findings}
    if Severity.NOT_ELIGIBLE in severities:
        return Bucket.NOT_ELIGIBLE
    return Bucket.NEEDS_CORRECTION if severities else Bucket.ELIGIBLE


def read_fact(fact: str, application: Application) -> Any:
    document = fact_document(fact)
    if document is None:
        return application.values.get(fact)
    data = application.documents.get(document)
    return data.values.get(fact.split(".")[2]) if data else None


def fact_document(fact: str) -> str | None:
    parts = fact.split(".")
    return parts[1] if parts[0] == "doc" and len(parts) == 3 else None


def publish_problems(scheme: Scheme) -> list[str]:
    """Everything that would make a published scheme unusable, in plain words."""
    problems = []
    if not scheme.fields:
        problems.append("Add at least one field.")
    for kind, items in (("field", scheme.fields), ("document", scheme.documents), ("rule", scheme.rules)):
        ids = [item.id for item in items]
        problems += [f"Duplicate {kind} id: {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for field in scheme.fields:
        if field.type == "choice" and not field.choices:
            problems.append(f"Field '{field.id}' needs choices.")
        if field.min_digits and field.max_digits and field.min_digits > field.max_digits:
            problems.append(f"Field '{field.id}' has min digits above max digits.")
    for rule in scheme.rules:
        document = fact_document(rule.fact)
        if (document and not scheme.document(document)) or (not document and not scheme.field(rule.fact)):
            problems.append(f"Rule '{rule.id}' uses unknown fact '{rule.fact}'.")
        if rule.op not in (RuleOp.EQ, RuleOp.IN_STATE) and _number(rule.value) is None:
            problems.append(f"Rule '{rule.id}' needs a number to compare with.")
        if rule.op == RuleOp.IN_STATE and rule.value not in places.STATES:
            problems.append(f"Rule '{rule.id}': no district list for '{rule.value}'.")
    return problems


def item_label(scheme: Scheme, target: str) -> LocalText:
    kind, _, key = target.partition(":")
    item = scheme.document(key) if kind == "doc" else scheme.field(key)
    return item.label if item else {"en": key}


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _passes(rule: Rule, actual: Any, today: date) -> bool:
    if actual is None:
        return False
    if rule.op == RuleOp.EQ:
        return str(actual).casefold() == str(rule.value).casefold()
    if rule.op == RuleOp.IN_STATE:
        return places.in_state(str(actual), str(rule.value))
    if rule.op == RuleOp.MAX_AGE_DAYS:
        try:
            return 0 <= (today - date.fromisoformat(str(actual))).days <= float(rule.value)
        except ValueError:
            return False
    left, right = _number(actual), _number(rule.value)
    if left is None or right is None:
        return False
    return {RuleOp.GTE: left >= right, RuleOp.LTE: left <= right,
            RuleOp.GT: left > right, RuleOp.LT: left < right}[rule.op]


def _rule_finding(scheme: Scheme, rule: Rule, actual: Any) -> Finding:
    document = fact_document(rule.fact)
    target = f"doc:{document}" if document else f"field:{rule.fact}"
    key = "missing_fact" if actual is None else "rule_failed"
    generic = phrases.all_languages(key, item=item_label(scheme, target))
    return Finding(
        rule_id=rule.id, label=rule.label, target=target, actual=actual, source_document=rule.source_document,
        # An unreadable value is never proof of ineligibility.
        severity=Severity.NEEDS_CORRECTION if actual is None else rule.severity,
        message=generic if actual is None else generic | rule.message,
    )


def _missing_document(scheme: Scheme, doc_id: str) -> Finding:
    target = f"doc:{doc_id}"
    return Finding(
        rule_id=f"document_{doc_id}", label="Required document is missing", target=target, source_document=doc_id,
        severity=Severity.NEEDS_CORRECTION,
        message=phrases.all_languages("missing_document", item=item_label(scheme, target)),
    )


def _mismatch(scheme: Scheme, item: Discrepancy) -> Finding:
    target = f"doc:{item.document}"
    return Finding(
        rule_id=f"match_{item.document}_{item.field}", label=f"Spoken {item.field} differs from document",
        severity=Severity.NEEDS_CORRECTION, source_document=item.document, target=target,
        actual=f"spoken {item.spoken}, document {item.in_document}",
        message=phrases.all_languages("mismatch_kept", item=item_label(scheme, f"field:{item.field}"),
                                      document=item_label(scheme, target)),
    )
