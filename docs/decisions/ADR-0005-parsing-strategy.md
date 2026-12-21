# ADR-0005 — Parsing strategy and default parser

- **Status:** accepted
- **Date:** 2026-12-21
- **Milestone:** M5

## Context

Extraction can only be as good as the text it is given. CUAD ships born-digital PDFs with a clean text layer,
but real intake includes scans and faxes with no text layer at all. We need a defensible default parser, and an
honest account of what OCR and a multimodal model buy — and cost — when the text layer is gone. We measured three
parsers (pypdf text-layer, Tesseract OCR, gpt-4o-mini vision) on a clean and a seeded-degraded copy of the same
contracts, scoring **parse quality (CER)** separately from **downstream extraction F1**, plus dollar cost and
latency.

## Results (dev subset, n=12 shortest contracts; see `docs/results.md` and `parse_study.png`)

| parser | variant | CER | downstream F1 | $/doc | s/doc |
|---|---|--:|--:|--:|--:|
| pypdf | clean | **0.003** | **0.737** | $0 | 0.04 |
| pypdf | degraded | 1.000 | 0.188 | $0 | 0.00 |
| tesseract | clean | 0.013 | 0.532 | $0 | 6.4 |
| tesseract | degraded | 0.460 | 0.501 | $0 | 12.3 |
| vision (gpt-4o-mini) | clean | 0.311 | 0.615 | $0.024 | 20.8 |
| vision (gpt-4o-mini) | degraded | 0.294 | 0.489 | $0.024 | 33.6 |

Three findings drove the decision:

1. **On a text layer, nothing beats reading it.** pypdf is near-perfect (CER 0.003), highest F1 (0.737), free, and
   instant. OCR and vision on clean pages only *add* cost and error.
2. **A parse failure is catastrophic downstream, and CER alone hides it.** The degraded (image-only) PDF drops
   pypdf's F1 from 0.737 to **0.188** — the text-layer cliff. And even *near-perfect* OCR (CER 0.013) costs ~20 F1
   points vs the text layer (0.532 vs 0.737): small OCR errors land in exactly the spans we extract (a date digit,
   a party name), so **CER is not a sufficient proxy for extraction quality** — which is why we measured both.
3. **The cheap multimodal model is unreliable as a parser — it refuses.** gpt-4o-mini returned *"I'm sorry, but I
   can't assist with that"* on **~32–36% of page images** (7/12 clean, 5/12 degraded docs), which is why its CER is
   ~0.3 even on clean pages. Its one virtue is stability (degraded CER ≈ clean CER), but the refusals cap its
   usefulness, and it is the only parser that costs real money ($0.024/doc) and the slowest (20–34 s/doc).

## Decision

**Route by whether a usable text layer exists:**

- **Default: pypdf (text layer).** Free, instant, best quality. Accept it when it returns enough text.
- **Fallback: Tesseract OCR** when the text layer is empty/degraded. On degraded docs it matches vision's
  downstream F1 (0.501 vs 0.489) at **zero dollar cost and half the latency** — the better cost/quality trade.
- **Vision is not adopted as a default parser** at this price/quality point: a ~third of pages are refused, and it
  is the slowest and only paid option. Keep the seam (it may win with a stronger model or a refusal-hardened
  prompt — see below), but do not route to it by default.

The **"OCR vs multimodal" verdict** the spec asked for: on these contracts, **OCR wins** — cheaper, faster, and
more reliable; the cheap multimodal model's spurious refusals make it unusable as-is.

## Options considered

- *Vision-first ("just use a multimodal model for everything").* Rejected: the refusal rate and cost make it the
  worst option here, not the best. A good example of why you measure instead of assuming the new tool wins.
- *OCR everything (skip the text-layer fast path).* Rejected: wastes ~6 s/doc and ~20 F1 points on the common case
  (born-digital PDFs) for no benefit.
- *CER as the parser-selection metric.* Rejected: it ranked tesseract-clean (CER 0.013) as nearly perfect while
  downstream F1 said otherwise. Parser choice is made on downstream F1 + cost; CER is a diagnostic, not the target.

## Consequences

- **Easier:** a cheap, fast default (text layer) with a free fallback (OCR); the expensive path (vision) is opt-in.
- **Cost accepted / caveats:** n=12 with short contracts — F1 gaps are directional, not tight; the vision result is
  specific to gpt-4o-mini at 150 DPI with a plain transcription prompt. The degradation is synthetic (seeded skew/
  blur/low-DPI/noise), a proxy for real scans.
- **Revisit when:** a production intake actually contains scans (re-measure OCR on real ones); a stronger or
  refusal-hardened vision model is worth re-testing; or a larger subset is needed to tighten the F1 estimates.

## Interview note

"I compared a text-layer reader, OCR, and a multimodal model on clean and degraded contracts, and I scored parse
quality separately from downstream extraction F1 on purpose — which paid off, because near-perfect OCR (1.3% CER)
still cost twenty F1 points, since the errors land in the fields you actually extract. The counterintuitive result
was that the cheap vision model was the *worst* parser: it refused to transcribe about a third of the page images,
and it was the slowest and only paid option. So the policy is: read the text layer when it exists, fall back to
free OCR when it doesn't, and don't reach for a multimodal model until you've proven it earns its cost."
