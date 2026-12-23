#!/usr/bin/env python3
"""Run one extraction pass over a split, score it, persist to DuckDB, and update docs/results.md.

This is the M3 entry point. It runs end-to-end on the **mock** provider with no API keys, which is how the
whole pipeline was built and tested before keys existed. When keys are present, ``--provider openai`` or
``--provider anthropic`` produces the first real per-field P/R table — same code path, one flag changed.

Examples
--------
    # No keys needed — proves pipeline + scorer wiring on the dev split:
    uv run python scripts/run_extraction.py --provider mock --mock-mode perfect --split dev

    # First real numbers (needs OPENAI_API_KEY in .env):
    uv run python scripts/run_extraction.py --provider openai --model gpt-4o-mini --split dev
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import UTC, datetime
from pathlib import Path

# Make 'src' importable when run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from docintel.config import load_settings  # noqa: E402
from docintel.data import load_contract_index, load_split  # noqa: E402
from docintel.eval import build_gold_set, score  # noqa: E402
from docintel.eval.prediction import GoldField  # noqa: E402
from docintel.extract import Extractor, ResponseCache, run_split  # noqa: E402
from docintel.extract.fewshot import build_examples_block, mine_exemplars  # noqa: E402
from docintel.extract.glossary import build_glossary_block  # noqa: E402
from docintel.extract.prompt import PromptVariant, build_system_prompt  # noqa: E402
from docintel.llm import build_provider  # noqa: E402
from docintel.obs import setup_tracing  # noqa: E402
from docintel.schema import TARGET_FIELDS, FieldType  # noqa: E402
from docintel.schema.extraction import extraction_model  # noqa: E402
from docintel.store import Database  # noqa: E402
from docintel.validate import GroundingMode, Repairer, Validator  # noqa: E402

_RESULTS = Path(__file__).resolve().parents[1] / "docs" / "results.md"
_RUNS_MARKER = "<!-- New run blocks are inserted directly below this line. -->"


# --------------------------------------------------------------------------- mock responders


def _gold_to_field_dict(g: GoldField, field_type: FieldType) -> dict[str, object]:
    if not g.present:
        return {"present": False, "value": None, "evidence_quote": None, "page": None}
    value = None if field_type is FieldType.CLAUSE_PRESENCE else g.raw_value
    return {
        "present": True,
        "value": value,
        "evidence_quote": g.evidence_spans[0] if g.evidence_spans else None,
        "page": None,
    }


def _mock_extraction(contract_id: str, gold: dict[str, GoldField], mode: str) -> dict[str, object]:
    """Build a raw extraction object for one contract from its gold, per mock mode."""
    out: dict[str, object] = {}
    for f in TARGET_FIELDS:
        g = gold[f.key]
        if mode == "empty":
            out[f.key] = {"present": False, "value": None, "evidence_quote": None, "page": None}
            continue
        field_obj = _gold_to_field_dict(g, f.field_type)
        if mode == "noisy":
            # Deterministic perturbation: drop ~1/4 of present fields (miss -> FN) and flip one
            # rare absent field to present (a hallucination), keyed by a stable hash.
            h = int(hashlib.sha1(f"{contract_id}:{f.key}".encode()).hexdigest(), 16)
            if g.present and h % 4 == 0:
                field_obj = {"present": False, "value": None, "evidence_quote": None, "page": None}
            elif not g.present and f.positive_rate < 0.1 and h % 23 == 0:
                field_obj = {"present": True, "value": None, "evidence_quote": "(fabricated)", "page": None}
        out[f.key] = field_obj
    return out


def _build_mock_responder(ordered: list[tuple[str, dict[str, GoldField]]], mode: str):
    """A stateless-looking responder that serves mock answers in call order (cache is off for mock)."""
    answers = iter(_mock_extraction(cid, gold, mode) for cid, gold in ordered)

    def responder(system: str, user: str) -> dict[str, object]:  # noqa: ARG001
        return next(answers)

    return responder


# --------------------------------------------------------------------------- results.md


def _run_block(run_id: str, header: str, report_md: str) -> str:
    return f"\n### {run_id}\n\n{header}\n\n{report_md}\n"


def _update_results(block: str) -> None:
    text = _RESULTS.read_text(encoding="utf-8")
    if _RUNS_MARKER not in text:
        _RESULTS.write_text(text + "\n" + block, encoding="utf-8")
        return
    text = text.replace(_RUNS_MARKER, _RUNS_MARKER + block, 1)
    _RESULTS.write_text(text, encoding="utf-8")


# --------------------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser(description="Run + score one extraction pass.")
    ap.add_argument("--provider", default="mock", choices=["mock", "openai", "anthropic"])
    ap.add_argument("--model", default=None, help="Override the provider's default model.")
    ap.add_argument("--split", default="dev", choices=["dev", "test", "pool"])
    ap.add_argument("--limit", type=int, default=None, help="Only the first N contracts (smoke runs).")
    ap.add_argument("--mock-mode", default="perfect", choices=["perfect", "empty", "noisy"])
    ap.add_argument("--no-cache", action="store_true", help="Bypass the response cache (real providers).")
    ap.add_argument("--no-db", action="store_true", help="Skip DuckDB persistence.")
    ap.add_argument("--no-results", action="store_true", help="Skip updating docs/results.md.")
    ap.add_argument(
        "--grounding",
        default="off",
        choices=["off", "flag", "enforce", "repair"],
        help="off (baseline) · flag (report only) · enforce (drop ungrounded positives) · "
        "repair (Layer 4: re-ask ungrounded fields, then keep+flag as low-confidence).",
    )
    ap.add_argument(
        "--prompt",
        default="precision",
        choices=["precision", "balanced"],
        help="System-prompt policy: precision (uniform bias) or balanced (field-type-aware recall).",
    )
    ap.add_argument(
        "--fewshot",
        action="store_true",
        help="Prepend one mined exemplar per field from the reserved pool310 split (few-shot).",
    )
    ap.add_argument(
        "--glossary",
        action="store_true",
        help="Inject the per-field contract-vocabulary glossary (domain context engineering).",
    )
    ap.add_argument(
        "--glossary-scope",
        default="all",
        choices=["all", "clause"],
        help="Which fields get a glossary note: all, or clause-presence only (where it helps recall "
        "without over-steering value fields). Only meaningful with --glossary.",
    )
    ap.add_argument("--notes", default="", help="Free-text note stored with the run.")
    args = ap.parse_args()

    settings = load_settings()

    # Load contracts for the split, joined to their text.
    split_ids = set(load_split(args.split))
    index = {r.contract_id: r for r in load_contract_index() if r.contract_id in split_ids}
    ordered_ids = sorted(split_ids)
    if args.limit is not None:
        ordered_ids = ordered_ids[: args.limit]

    missing = [cid for cid in ordered_ids if cid not in index or not index[cid].has_text]
    if missing:
        print(f"WARNING: {len(missing)} contracts have no text and will be skipped.", file=sys.stderr)
    ordered_ids = [cid for cid in ordered_ids if cid in index and index[cid].has_text]

    gold_set = build_gold_set([index[cid] for cid in ordered_ids])
    contracts = [
        (cid, index[cid].txt_path.read_text(encoding="utf-8", errors="ignore"))  # type: ignore[union-attr]
        for cid in ordered_ids
    ]

    # Build the provider (mock needs a gold-derived responder; real providers need a key).
    mock_responder = None
    use_cache = not args.no_cache and args.provider != "mock"
    if args.provider == "mock":
        ordered_gold = [(cid, gold_set[cid]) for cid in ordered_ids]
        mock_responder = _build_mock_responder(ordered_gold, args.mock_mode)
    provider = build_provider(
        args.provider, settings, model=args.model, mock_responder=mock_responder or _noop_responder
    )

    cache = ResponseCache(settings.cache_dir) if use_cache else None
    tracer = setup_tracing(settings.phoenix_endpoint, settings.tracing_enabled)
    mode = GroundingMode(args.grounding)
    variant = PromptVariant(args.prompt)
    fewshot_block = ""
    if args.fewshot:
        full = {r.contract_id: r for r in load_contract_index()}  # index above is split-filtered
        pool = [full[c] for c in load_split("pool") if c in full and full[c].has_text]
        exemplars = mine_exemplars(pool)
        fewshot_block = build_examples_block(exemplars)
        print(f"Few-shot: {len(exemplars)} exemplars from {len(pool)} pool contracts.")
    glossary_block = ""
    if args.glossary:
        gloss_fields = TARGET_FIELDS
        if args.glossary_scope == "clause":
            gloss_fields = tuple(f for f in TARGET_FIELDS if f.field_type is FieldType.CLAUSE_PRESENCE)
        glossary_block = build_glossary_block(gloss_fields)
        print(
            f"Glossary: contract-vocabulary block injected (scope={args.glossary_scope}, "
            f"{len(gloss_fields)} fields)."
        )
    validator = Validator(mode)
    repairer = Repairer(provider, cache=cache, tracer=tracer) if mode is GroundingMode.REPAIR else None
    extractor = Extractor(
        provider,
        cache=cache,
        tracer=tracer,
        validator=validator,
        repairer=repairer,
        prompt_variant=variant,
        fewshot_examples=fewshot_block,
        glossary=glossary_block,
    )

    print(f"Running {args.provider} ({provider.model}) on {len(contracts)} contracts from '{args.split}'...")

    def progress(i: int, cid: str, rec) -> None:  # noqa: ANN001
        flag = " [cache]" if rec.cached else ""
        print(f"  [{i + 1}/{len(contracts)}] {cid[:60]:<60} ${rec.cost_usd:.4f}{flag}")

    run = run_split(extractor, contracts, on_progress=progress)
    report = score(run.predictions, gold_set)

    # Identify the run.
    config_hash = _config_hash(
        args.provider, provider.model, settings, variant, fewshot_block, glossary_block
    )
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    label = provider.model if args.provider != "mock" else f"mock-{args.mock_mode}"
    grounding_tag = f"-g-{args.grounding}" if args.grounding != "off" else ""
    prompt_tag = f"-p-{args.prompt}" if args.prompt != "precision" else ""
    fewshot_tag = "-fewshot" if args.fewshot else ""
    glossary_tag = ""
    if args.glossary:
        glossary_tag = "-glossary" + (f"-{args.glossary_scope}" if args.glossary_scope != "all" else "")
    run_id = (
        f"{args.provider}-{label}-{args.split}{grounding_tag}{prompt_tag}{fewshot_tag}{glossary_tag}-{stamp}"
    )

    o = report.overall
    v = run.validation
    print("\n" + "=" * 70)
    print(f"Run: {run_id}")
    print(
        f"macro-F1 {o.macro_f1:.3f}  macro-P {o.macro_precision:.3f}  macro-R {o.macro_recall:.3f}  "
        f"halluc {o.mean_hallucination_rate:.1%}"
    )
    print(
        f"cost ${run.total_cost_usd:.4f}  (${run.cost_per_contract:.4f}/contract)  "
        f"latency {run.total_latency_s:.1f}s  cache-hits {run.n_cached}/{len(run.calls)}"
    )
    if v.mode != "off":
        print(
            f"grounding [{v.mode}]  present-checked {v.n_present_checked}  "
            f"ungrounded {v.n_ungrounded}  suppressed {v.n_suppressed}"
        )
    rp = run.repair
    if rp.n_repair_calls:
        print(
            f"repair  targeted {rp.n_targeted}  recovered {rp.n_recovered}  "
            f"flipped-absent {rp.n_flipped_absent}  low-confidence {rp.n_low_confidence}  "
            f"calls {rp.n_repair_calls}"
        )
    print("=" * 70)
    print(report.to_markdown())

    if not args.no_db:
        with Database(settings.db_path) as db:
            db.insert_run(
                run_id=run_id,
                provider=args.provider,
                model=provider.model,
                split=args.split,
                n_contracts=run.n_contracts,
                temperature=provider.temperature,
                max_tokens=provider.max_tokens,
                config_hash=config_hash,
                total_cost_usd=run.total_cost_usd,
                total_latency_s=run.total_latency_s,
                n_cached=run.n_cached,
                report=report,
                notes=args.notes
                or (f"mock/{args.mock_mode} — pipeline check" if args.provider == "mock" else ""),
            )
            db.insert_calls(run_id, run.calls)
            db.insert_predictions(run_id, run.predictions)
            db.insert_scores(run_id, report)
        print(f"\nPersisted to {settings.db_path}")

    # results.md is the reportable record — only real-provider runs write to it. Mock runs are
    # pipeline checks (printed + persisted to the scratch DuckDB), so they never pollute it.
    write_results = not args.no_results and args.provider != "mock"
    if write_results:
        tag = "real provider"
        grounding_line = (
            f"\n- grounding **{v.mode}** · present-checked {v.n_present_checked} · "
            f"ungrounded {v.n_ungrounded} · suppressed {v.n_suppressed}"
            if v.mode != "off"
            else ""
        )
        if run.repair.n_repair_calls:
            rp = run.repair
            grounding_line += (
                f"\n- repair · targeted {rp.n_targeted} · recovered {rp.n_recovered} · "
                f"flipped-absent {rp.n_flipped_absent} · low-confidence {rp.n_low_confidence} · "
                f"calls {rp.n_repair_calls}"
            )
        header = (
            f"**{args.provider}** · `{provider.model}` · split **{args.split}** "
            f"({run.n_contracts} contracts) · {tag}\n\n"
            f"- macro-F1 **{o.macro_f1:.3f}** (95% CI {o.macro_f1_ci.lo:.3f}–{o.macro_f1_ci.hi:.3f}) · "
            f"macro-P {o.macro_precision:.3f} · macro-R {o.macro_recall:.3f}\n"
            f"- mean hallucination rate {o.mean_hallucination_rate:.1%} · "
            f"cost ${run.total_cost_usd:.4f} (${run.cost_per_contract:.4f}/contract) · "
            f"config `{config_hash}`{grounding_line}"
        )
        _update_results(_run_block(run_id, header, report.to_markdown()))
        print(f"Updated {_RESULTS}")

    return 0


def _noop_responder(system: str, user: str) -> dict[str, object]:  # noqa: ARG001
    return {}


def _config_hash(  # noqa: ANN001
    provider: str, model: str, settings, variant: PromptVariant, fewshot: str, glossary: str = ""
) -> str:
    h = hashlib.sha256()
    schema_json = str(extraction_model().model_json_schema())
    for part in (
        provider,
        model,
        f"{settings.temperature}",
        f"{settings.max_output_tokens}",
        build_system_prompt(variant),
        fewshot,
        glossary,
        schema_json,
    ):
        h.update(part.encode("utf-8"))
    return h.hexdigest()[:12]


if __name__ == "__main__":
    raise SystemExit(main())
