# ADR-0004 — Validation strategy

- **Status:** accepted
- **Date:** 2026-12-21
- **Milestone:** M4

## Context

Raw structured extraction is plausible but not trustworthy: a model can assert a field is present, give a
confident value, and cite a quote that isn't actually in the contract. For a document-intelligence system the
expensive error is a *wrong* value stated with confidence, more than a *missing* one. We want validation layers
that (a) run at inference time with no access to gold, so they work in production, and (b) have their effect
*measured* as an ablation, not assumed.

## Decision

Validation is layered, each layer gold-free:

- **Layer 2 — semantics (normalized formats).** One normalizer per field type, in `eval.normalize`, shared by
  the matcher and the output. Durations → days, dates → ISO, jurisdictions canonicalized, parties → name sets.
  (See ADR-0003; hardened in build-journal Entry 10 to read spelled-out and punctuation-glued numbers.)
- **Layer 3 — grounding.** Every present field must cite a quote that actually appears in the source contract.
  `validate.grounding` scores a quote in `[0,1]`: a normalized **substring** match scores 1.0; otherwise
  **token recall** of the quote against the contract. Below `GROUNDING_MIN = 0.75` the field is *ungrounded*.
  Three modes (`validate.Validator`): `off` (baseline), `flag` (report only — scores unchanged), and
  `enforce` (drop an ungrounded positive to absent — the precision lever).
- **Layer 4 — repair.** For each ungrounded field, one targeted follow-up call (`validate.repair`) naming the
  field and why its quote was rejected. Re-ground the answer and resolve to exactly one of: *recovered* (new
  grounded quote), *flipped absent* (model backs off), or *low-confidence* (still ungrounded — kept so recall is
  preserved, but flagged for review). Nothing is dropped without being surfaced. The repair call shares the
  response cache, so only the first run spends the extra tokens.

Grounding is **gold-free and runs after the response cache**, so re-scoring an ablation costs no API calls.

## Options considered

- *Verbatim-only grounding (exact substring).* Rejected as the sole rule: real citations survive light editing
  (elided words, OCR, "…"); token-recall absorbs that while still failing invented quotes.
- *Fuzzy windowed / alignment match (e.g. `SequenceMatcher` over tokens).* Deferred: O(n·m) over contracts up to
  ~50k tokens × 16 fields × 50 contracts is too slow for the loop, and the substring + token-recall pair already
  separates grounded from fabricated on the dev split. Revisit if short common-word quotes prove a problem.
- *Always enforce (suppress ungrounded) as the default.* Rejected as a blanket default — the ablation shows it
  costs recall on clause-presence fields (see below). Enforcement is a per-use-case knob, not a global on.

## Consequences (measured on dev50, from cache — $0)

Grounding's effect is **model-dependent**:

- **claude-haiku-5-5: 0 of 418 present fields ungrounded.** Its citations are all real, so `enforce` changes
  nothing — a strong trust signal for the stronger model.
- **gpt-4o-mini: 11 of 404 ungrounded.** `enforce` → macro-**precision 0.705 → 0.735** (+0.030), recall
  0.650 → 0.629 (−0.021), macro-F1 0.659 → 0.650 (−0.009), hallucination 15.0% → 14.2%. Precision rises as
  designed; two value fields reach P=1.00. The small F1 dip is recall lost on **clause-presence** fields where a
  *correct* "yes" was backed by a paraphrase rather than a verbatim quote — a grounding false-positive.

**Takeaway:** grounding is a safety net the weaker model needs and the stronger one doesn't. Because it can
suppress a correct-but-paraphrased clause call, `enforce` is best scoped to value fields (or paired with Layer-4
repair) rather than applied blanket; `flag` is the safe default for observability.

**Layer 4 (repair), gpt-4o-mini dev50:** of the 11 ungrounded fields, the model (re-asked) flipped 10 to absent
and recovered 1 — macro-P 0.705 → **0.739**, recall 0.650 → 0.636, macro-F1 0.659 → 0.656, hallucination
15.0% → 14.2%, for 2 extra calls (~$0.004). Repair **dominates `enforce`** on all three of P/R/F1 because it
salvages the recoverable field instead of dropping it, and it leaves macro-F1 within noise of the baseline while
buying precision. Haiku has nothing ungrounded, so repair is a no-op there. **Repair is the recommended default
for the weaker model; `flag` suffices for the stronger one.**

- **Revisit when:** per-field-type enforcement (value vs clause-presence) is worth the complexity; and when a
  stricter fuzzy-window grounding match would change which fields are flagged.

## Interview note

"Validation is layered and every layer is gold-free, so it runs in production, not just on the eval set. The
grounding layer checks that the quote the model cites is actually in the contract — substring first, token-recall
as a fuzzy fallback. I didn't assume it helped; I ran it as an ablation. It caught zero bad citations from the
stronger model and eleven from the cheaper one, and in enforce mode it traded about two points of recall for three
of precision on the cheaper model — which is the right trade when a confident wrong answer costs more than a miss.
The interesting failure was that enforce sometimes suppressed a correct clause-presence call backed by a
paraphrase. So I added a repair layer: instead of dropping an ungrounded field, re-ask the model about just that
field. On the cheaper model it conceded ten of eleven ungrounded claims and salvaged one — which recovered the
recall enforce had thrown away while keeping the precision gain. Nothing gets dropped without being surfaced."
