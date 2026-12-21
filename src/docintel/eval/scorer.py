"""The scorer: predictions + gold -> per-field / per-type / overall metrics with bootstrap CIs.

Scoring unit is one (contract, field). Outcome rules:
  - gold present, predicted present, value matches   -> TP
  - gold present, predicted present, value mismatch  -> FP and FN (a wrong extraction is both)
  - gold present, predicted absent                   -> FN
  - gold absent,  predicted present                  -> FP (a hallucination)
  - gold absent,  predicted absent                   -> TN (not counted in P/R)

Metrics per field: precision, recall, F1 (+ bootstrapped 95% CI on F1), hallucination rate
(fraction of gold-absent contracts predicted present), and mean evidence overlap (grounding quality).
Rollups: macro (mean over fields) and micro (pooled counts), per type and overall.

Convention: precision/recall are 1.0 when their denominator is 0 (nothing predicted / nothing to find),
so a field correctly left empty is not punished; F1 is 0 when precision+recall is 0.
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass

from docintel.eval.matchers import evidence_overlap, values_match
from docintel.eval.prediction import ContractPrediction, FieldPrediction, GoldSet
from docintel.schema import TARGET_FIELDS, FieldSpec, FieldType

_BOOTSTRAP_SAMPLES = 1000
_BOOTSTRAP_SEED = 20261221


@dataclass(frozen=True, slots=True)
class _Obs:
    """One (contract, field) outcome, kept per-contract so we can bootstrap over contracts."""

    tp: int
    fp: int
    fn: int
    gold_pos: int
    gold_neg: int
    halluc: int  # gold absent but predicted present
    overlap: float | None  # grounding overlap when both present; else None


@dataclass(frozen=True, slots=True)
class CI:
    lo: float
    hi: float


@dataclass(frozen=True, slots=True)
class FieldScore:
    key: str
    name: str
    field_type: str
    n: int
    support: int  # gold-present contracts
    negatives: int  # gold-absent contracts
    tp: int
    fp: int
    fn: int
    precision: float
    recall: float
    f1: float
    f1_ci: CI
    hallucination_rate: float
    evidence_overlap: float
    evidence_n: int


@dataclass(frozen=True, slots=True)
class GroupScore:
    label: str
    n_fields: int
    macro_precision: float
    macro_recall: float
    macro_f1: float
    macro_f1_ci: CI
    micro_precision: float
    micro_recall: float
    micro_f1: float
    mean_hallucination_rate: float


@dataclass(frozen=True, slots=True)
class ScoreReport:
    per_field: dict[str, FieldScore]
    per_type: dict[str, GroupScore]
    overall: GroupScore

    def to_markdown(self) -> str:
        return _render_markdown(self)


# --------------------------------------------------------------------------- core


def _classify(
    field: FieldSpec,
    gold_present: bool,
    gold_raw: str | None,
    gold_spans: tuple[str, ...],
    pred: FieldPrediction,
) -> _Obs:
    matched = False
    if gold_present and pred.present:
        if field.field_type is FieldType.CLAUSE_PRESENCE:
            matched = True
        else:
            matched = values_match(field.field_type, gold_raw, pred.value)

    tp = int(gold_present and pred.present and matched)
    wrong_value = gold_present and pred.present and not matched
    fp = int((not gold_present and pred.present) or wrong_value)
    fn = int((gold_present and not pred.present) or wrong_value)

    overlap: float | None = None
    if gold_present and pred.present and gold_spans:
        overlap = evidence_overlap(pred.evidence_quote, gold_spans)

    return _Obs(
        tp=tp,
        fp=fp,
        fn=fn,
        gold_pos=int(gold_present),
        gold_neg=int(not gold_present),
        halluc=int(not gold_present and pred.present),
        overlap=overlap,
    )


def _pr_f1(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return precision, recall, f1


def _f1_from_obs(obs: list[_Obs]) -> float:
    tp = sum(o.tp for o in obs)
    fp = sum(o.fp for o in obs)
    fn = sum(o.fn for o in obs)
    return _pr_f1(tp, fp, fn)[2]


def _bootstrap_f1_ci(obs: list[_Obs], rng: random.Random, samples: int) -> CI:
    if not obs or samples <= 0:
        f1 = _f1_from_obs(obs)
        return CI(f1, f1)
    n = len(obs)
    vals: list[float] = []
    for _ in range(samples):
        resampled = [obs[rng.randrange(n)] for _ in range(n)]
        vals.append(_f1_from_obs(resampled))
    vals.sort()
    lo = vals[int(0.025 * (samples - 1))]
    hi = vals[int(0.975 * (samples - 1))]
    return CI(lo, hi)


def score(
    predictions: dict[str, ContractPrediction],
    gold_set: GoldSet,
    fields: tuple[FieldSpec, ...] = TARGET_FIELDS,
    bootstrap_samples: int = _BOOTSTRAP_SAMPLES,
    seed: int = _BOOTSTRAP_SEED,
) -> ScoreReport:
    """Score predictions against gold. Only contracts present in both are scored."""
    contract_ids = [cid for cid in gold_set if cid in predictions]
    rng = random.Random(seed)

    obs_by_field: dict[str, list[_Obs]] = {}
    for field in fields:
        obs_list: list[_Obs] = []
        for cid in contract_ids:
            g = gold_set[cid][field.key]
            pred = predictions[cid].fields.get(field.key, FieldPrediction(present=False))
            obs_list.append(_classify(field, g.present, g.raw_value, g.evidence_spans, pred))
        obs_by_field[field.key] = obs_list

    per_field: dict[str, FieldScore] = {}
    for field in fields:
        obs = obs_by_field[field.key]
        tp, fp, fn = sum(o.tp for o in obs), sum(o.fp for o in obs), sum(o.fn for o in obs)
        precision, recall, f1 = _pr_f1(tp, fp, fn)
        gold_neg = sum(o.gold_neg for o in obs)
        halluc = sum(o.halluc for o in obs)
        overlaps = [o.overlap for o in obs if o.overlap is not None]
        per_field[field.key] = FieldScore(
            key=field.key,
            name=field.name,
            field_type=field.field_type.value,
            n=len(obs),
            support=sum(o.gold_pos for o in obs),
            negatives=gold_neg,
            tp=tp,
            fp=fp,
            fn=fn,
            precision=precision,
            recall=recall,
            f1=f1,
            f1_ci=_bootstrap_f1_ci(obs, rng, bootstrap_samples),
            hallucination_rate=(halluc / gold_neg if gold_neg else 0.0),
            evidence_overlap=(sum(overlaps) / len(overlaps) if overlaps else 0.0),
            evidence_n=len(overlaps),
        )

    per_type: dict[str, GroupScore] = {}
    for ftype in FieldType:
        keys = [f.key for f in fields if f.field_type is ftype]
        if keys:
            per_type[ftype.value] = _group_score(
                ftype.value, keys, obs_by_field, per_field, contract_ids, rng, bootstrap_samples
            )

    overall = _group_score(
        "overall", [f.key for f in fields], obs_by_field, per_field, contract_ids, rng, bootstrap_samples
    )
    return ScoreReport(per_field=per_field, per_type=per_type, overall=overall)


def _group_score(
    label: str,
    keys: list[str],
    obs_by_field: dict[str, list[_Obs]],
    per_field: dict[str, FieldScore],
    contract_ids: list[str],
    rng: random.Random,
    samples: int,
) -> GroupScore:
    macro_p = _mean(per_field[k].precision for k in keys)
    macro_r = _mean(per_field[k].recall for k in keys)
    macro_f1 = _mean(per_field[k].f1 for k in keys)

    tp = sum(per_field[k].tp for k in keys)
    fp = sum(per_field[k].fp for k in keys)
    fn = sum(per_field[k].fn for k in keys)
    micro_p, micro_r, micro_f1 = _pr_f1(tp, fp, fn)

    # Macro-F1 CI: resample *contracts* (rows), recompute every field's F1, average.
    macro_ci = _bootstrap_macro_f1_ci(keys, obs_by_field, len(contract_ids), rng, samples)

    return GroupScore(
        label=label,
        n_fields=len(keys),
        macro_precision=macro_p,
        macro_recall=macro_r,
        macro_f1=macro_f1,
        macro_f1_ci=macro_ci,
        micro_precision=micro_p,
        micro_recall=micro_r,
        micro_f1=micro_f1,
        mean_hallucination_rate=_mean(per_field[k].hallucination_rate for k in keys),
    )


def _bootstrap_macro_f1_ci(
    keys: list[str], obs_by_field: dict[str, list[_Obs]], n: int, rng: random.Random, samples: int
) -> CI:
    if n == 0 or samples <= 0 or not keys:
        return CI(0.0, 0.0)
    vals: list[float] = []
    for _ in range(samples):
        idx = [rng.randrange(n) for _ in range(n)]
        field_f1s = [_f1_from_obs([obs_by_field[k][i] for i in idx]) for k in keys]
        vals.append(sum(field_f1s) / len(field_f1s))
    vals.sort()
    return CI(vals[int(0.025 * (samples - 1))], vals[int(0.975 * (samples - 1))])


def _mean(xs: Iterable[float]) -> float:
    values = list(xs)
    return sum(values) / len(values) if values else 0.0


# --------------------------------------------------------------------------- rendering


def _render_markdown(report: ScoreReport) -> str:
    lines: list[str] = []
    w = lines.append
    o = report.overall
    w("## Overall\n")
    w(
        f"- **macro-F1**: {o.macro_f1:.3f} (95% CI {o.macro_f1_ci.lo:.3f}–{o.macro_f1_ci.hi:.3f}) "
        f"· macro-P {o.macro_precision:.3f} · macro-R {o.macro_recall:.3f}"
    )
    w(f"- micro-F1 {o.micro_f1:.3f} · mean hallucination rate {o.mean_hallucination_rate:.1%}\n")

    w("## By field type\n")
    w("| Type | fields | macro-P | macro-R | macro-F1 (95% CI) | mean halluc. |")
    w("|---|--:|--:|--:|--:|--:|")
    for label, g in report.per_type.items():
        w(
            f"| {label} | {g.n_fields} | {g.macro_precision:.2f} | {g.macro_recall:.2f} "
            f"| {g.macro_f1:.2f} ({g.macro_f1_ci.lo:.2f}–{g.macro_f1_ci.hi:.2f}) "
            f"| {g.mean_hallucination_rate:.0%} |"
        )
    w("")

    w("## By field\n")
    w("| Field | type | support | P | R | F1 (95% CI) | halluc. | evid. overlap |")
    w("|---|---|--:|--:|--:|--:|--:|--:|")
    for s in report.per_field.values():
        w(
            f"| {s.name} | {s.field_type} | {s.support} | {s.precision:.2f} | {s.recall:.2f} "
            f"| {s.f1:.2f} ({s.f1_ci.lo:.2f}–{s.f1_ci.hi:.2f}) | {s.hallucination_rate:.0%} "
            f"| {s.evidence_overlap:.2f} |"
        )
    w("")
    return "\n".join(lines)
