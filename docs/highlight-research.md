# Highlight Detection — Research Notes & Upgrade Plan

Source-of-truth for what cliper's highlight scoring does today, what the
state-of-the-art looks like in 2025-2026, and what we're shipping next. Compiled
via the `research-pro-max` skill on 2026-05-06; sources verified across at
least two independent references per non-trivial claim.

## TL;DR

Cliper's `Hook / Flow / Value / Trend` scoring already matches OpusClip's
actual published model 1:1. The four highest-leverage upgrades surfaced by
the research, in priority order:

1. **YouTube retention heatmap** — real engagement data, free, no ML.
2. **Audio-energy / RMS peaks** — catches laughs, applause, music drops
   that text-only scoring misses.
3. **Hot-hook sub-scores** — `conflict / surprise / reaction / payoff`
   plus a `context_penalty`.
4. **Length-aware nudge** — bias toward the 30-45s viral median.

Two more deferred to a later iteration: two-pass rank-then-transcribe (Whisper
cost win) and 6s hook-teaser prepend (UI implication).

## What OpusClip actually does (verified across 3 sources)

OpusClip's virality score is **0-99** and combines four factors. The same
breakdown appears in their docs, their 2026 anatomy-of-viral-TikTok blog post
(13.5M clips analyzed), and a third-party explainer.

| Factor | What it measures |
|---|---|
| **Hook** | First 3s — does the opening grab attention and relate to the topic? |
| **Flow** | Pacing + coherence — momentum, logical progression, no dead space |
| **Value** | Educational / entertaining / emotional benefit to the viewer |
| **Trend** | Alignment with current viral patterns + popular formats |

Empirical findings from the 13.5M-clip study:
- Viral-tier **median is 41 seconds**; 30-45s is the sweet spot.
- "Project & Product Showcase" hooks 2× the lowest-ranked hook type.
- Burned-in animated captions are present in 80%+ of viral-tier clips.
- Viral-tier uses **10.4 hashtags** on average vs 4.8 for bottom-tier.

Sources:
- [opusclip-c3e48c12.mintlify.app/.../virality-score](https://opusclip-c3e48c12.mintlify.app/docs/article/virality-score) (vendor docs)
- [opus.pro/blog/anatomy-of-a-viral-tiktok-2026 (2026-04-17)](https://www.opus.pro/blog/anatomy-of-a-viral-tiktok-2026)
- [opus.pro/blog/how-ai-video-clipping-reveals-hidden-viral-moments](https://www.opus.pro/blog/how-ai-video-clipping-reveals-hidden-viral-moments)

## What cliper already does

Matches OpusClip exactly on the four-factor scoring model (see
`pipeline/llm_providers/_validation.py`). Plus:

- Multi-provider LLM dispatch (OpusClip is closed; cliper supports 11
  providers including the OAuth path for free Claude Pro/Max usage).
- Indonesian-first prompt tuning (cultural context advantage on
  Bahasa Indonesia content).
- Hook overlay drawtext on the first 2.5s, matching the "first 3s
  attention" finding.
- Word-pop karaoke captions, matching the "burned-in animated captions"
  finding from OpusClip's 13.5M study.

## Open-source projects worth borrowing from

| Repo | Pattern worth adopting |
|---|---|
| [chang-pro/viral-hook-extractor](https://github.com/chang-pro/viral-hook-extractor) | Hot-hook sub-scores: `conflict`, `surprise`, `reaction`, `payoff`, `context_penalty`; `--hook-profile hot\|balanced\|story` toggle for content type |
| [AI-Nate/Cut-AI](https://github.com/AI-Nate/Cut-AI) | Per-platform draft generation (TikTok / LinkedIn / YouTube Shorts each get tailored captions); content-type categorization (`viral_story` / `viral_insight` / `viral_practical`) |
| [bilusss/ViralClipsFinder](https://github.com/bilusss/ViralClipsFinder) | **YouTube heatmap as ground-truth label** — top 1-5% of heatmap = viral; multi-modal feature stack (RMS, MFCC, sentiment, ResNet-50) trained on this signal |
| [anl331/vid-clipper](https://github.com/anl331/vid-clipper) | 6s hook teaser auto-prepended from the most engaging moment inside the chosen clip |
| [video-db/PromptClip](https://github.com/video-db/PromptClip) (174★) | Natural-language prompt → clip ("show funny moments") with bigger user-prompt customization |

## Academic SOTA (2024-2026, Tier 1)

The audio modality is the most under-utilized signal in highlight detection,
and pause duration / RMS energy carry surprisingly strong saliency. Multiple
2024-2026 papers converge on this finding.

| Paper | Headline |
|---|---|
| [HilAIt — Stanford CS231n 2024](https://cs231n.stanford.edu/2024/papers/hilait-automatic-video-highlighting-system-leveraging-audio-text.pdf) | Multi-modal scoring formula: `0.3*chat + 0.3*audio + 0.3*game_API + 0.5*0.1*emotion + 0.1*surprise` |
| [VideoLights — HF Papers 2412.01558](http://huggingface.co/papers/2412.01558) | Joint moment retrieval + highlight detection transformer; SOTA on QVHighlights / TVSum / Charades-STA |
| [Sounding Highlights / DAViHD — arXiv 2602.03891](https://arxiv.org/html/2602.03891v1) | Dual-pathway audio encoder (semantic + dynamic); audio-only configuration **surpasses conventional audio-visual** when audio is properly modeled |
| [Chapter-Llama — arXiv 2504.00072](https://arxiv.org/html/2504.00072v1) | Speech-guided frame selection + LLM with long context → 45.3 vs 26.7 F1 over prior SOTA on hour-long videos |
| [Beyond Transcripts — arXiv 2602.08979](https://arxiv.org/pdf/2602.08979) | Pause duration drives **nearly all gains** when augmenting text-based segmentation with acoustic features |

Standard benchmarks: QVHighlights, TVSum, YouTube Highlights, Mr.HiSum.

## Upgrade plan

Implementation order = priority order. Each step gets its own commit; tests
required before the commit lands.

### 1. YouTube retention heatmap (highest leverage)

YouTube exposes per-video viewer-retention data inside the watch-page
`playerResponse` JSON (`heatmap` field, no API key). Top 1-5% values are the
"viral peaks" — a real engagement signal that beats LLM vibes for source URLs.

Plan:
- `pipeline/yt_heatmap.py` parses the watch page and returns
  `[(start_s, end_s, intensity_norm), ...]`.
- `pipeline/highlight_detector.py` post-processes LLM scores: if a
  candidate window overlaps a top-N% heatmap region, bump
  `virality_score` by a configurable amount (default +5 capped at 99).
- Fail-open: if not a YT URL, or heatmap missing, no behaviour change.

### 2. Audio-energy / RMS peak detector

Ffmpeg-only — use `astats` filter to dump per-second RMS, parse, threshold,
return peak windows. Boosts segment scores when a peak overlaps.

Plan:
- `pipeline/audio_energy.py` — `find_peak_windows(audio_path, top_pct=10)`
- Highlight detector applies a smaller boost than the heatmap (LLM-grade
  signal, not ground truth) — default +3.
- Fail-open if ffmpeg flakes.

### 3. Hot-hook sub-scores in LLM prompt

Extend `_validation.py` schema + Indonesian prompt with:
`conflict_score`, `surprise_score`, `reaction_score`, `payoff_score`,
`context_penalty` (each 0-25 like the existing sub-scores).

`virality_score` becomes a weighted combination — preserving back-compat for
existing clients reading the field. Add a `--hook-profile` env switch
(`hot` / `balanced` / `story`) that re-weights the LLM prompt's emphasis.

### 4. Length-aware scoring nudge

Apply a length curve to the final score:
```
nudge =  +3 for 30 ≤ dur ≤ 45
         +1 for 20 ≤ dur < 30 or 45 < dur ≤ 60
          0 elsewhere
```
Tunable; default-on. Backed by OpusClip's 41s viral-tier median.

## Deferred (next iteration)

| Idea | Why deferred |
|---|---|
| Two-pass rank-then-transcribe | Saves Whisper minutes but requires reordering the pipeline; touches main.py + workers + rerender path |
| 6s hook teaser prepend | Filter-graph rework + needs a dashboard preview; ship after the four scoring upgrades land |
| Per-platform caption draft generation | Phase 8 scoping (social scheduling) |
| YouTube heatmap as training label for a learned ranker | Needs a corpus + offline training pipeline; current LLM scoring is good enough |

## Built-in canonical prompt (English)

The default highlight-detection prompt is canonical English. The LLM gets
English instructions, but is explicitly told to mirror the transcript's
language for every generated text field (`title`, `hook`, `caption`, etc.) —
so an Indonesian source video still produces Indonesian outputs without
needing a separate prompt.

### Why English by default

1. **Tooling references converge on English.** The strongest reference
   prompts in the wild (OpenShorts, chang-pro, AI-Nate, dansugc/reelclaw)
   are all English. Picking English makes future prompt-engineering
   contributions copy-pasteable from those.
2. **LLM training data is English-dominant.** Frontier models are best at
   following instructions written in English; the qualitative gap between
   Indonesian and English prompt-following is real for fine-grained schema
   compliance (sub-score formulas, JSON shape).
3. **Output language ≠ prompt language.** The "mirror the transcript's
   language" rule decouples the two — a single canonical prompt serves
   every video language without a prompt-zoo.

### Best-practice elements baked in

| Element | Source |
|---|---|
| Persona: "senior short-form video editor" | OpenShorts |
| Strict ffmpeg time contract (numeric only, ≤3 decimals, 0 ≤ start < end ≤ end_of_video) | OpenShorts |
| Cut on silence; ±0.2-0.4 s padding around hook/payoff; never cut mid-word | OpenShorts |
| Strict exclusions list (no intros/outros, no sponsorship-only, no high-context-debt clips) | OpenShorts + Drozd anti-patterns |
| Output-language MUST mirror transcript language | OpenShorts |
| 4-factor (Hook/Flow/Value/Trend) + 4-hot-hook + context_penalty | cliper + chang-pro |
| Per-clip platform metadata (caption / hashtags / cta) | cliper + AI-Nate |
| JSON-only output, no markdown fences, no prose | All sources |
| Sort by overall_score descending | OpenShorts + cliper |

### Reference URLs

- [OpenShorts viral-detection prompt](https://mintlify.com/mutonby/openshorts/features/viral-detection)
- [chang-pro/viral-hook-extractor](https://github.com/chang-pro/viral-hook-extractor)
- [AI-Nate/Cut-AI](https://github.com/AI-Nate/Cut-AI)
- [dansugc/reelclaw — virality-scoring.md](https://github.com/dansugc/reelclaw/blob/HEAD/references/virality-scoring.md)

## Decision log

- **English canonical prompt + language-mirror outputs** (this iteration).
  Trade Indonesian-first prompt for English instructions, but the LLM still
  generates outputs in whatever language the transcript is in. Net result
  is an Indonesian source video produces Indonesian captions/hooks just
  as before, while English / Spanish / Tagalog / etc. sources work
  out-of-the-box without forking the prompt.
- **Roll our own scoring instead of adopting a library.** No mature OSS
  highlight-detector library exists; the closest open repos are all
  thin LLM-prompt wrappers (chang-pro, AI-Nate, anl331). Our pipeline
  already has the LLM dispatch + provider matrix worth more than what
  any of them ship.
- **Keep the LLM as the primary scorer.** Heatmap and audio-energy are
  *boosters*, not replacements — they ground the LLM's score in real
  engagement / acoustic signals but the LLM's qualitative read of the
  transcript is still the load-bearing input.
- **Skip a multi-modal trained model.** Mr.HiSum / QVHighlights training
  is out of scope for a local-first dashboard; leave that to a future
  research iteration if the heatmap+RMS combo proves insufficient.
