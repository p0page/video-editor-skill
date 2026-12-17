# Local editing checks

Select only the evidence needed. For a direct edit or an audiovisual judgment, skip this tool if it adds nothing.

| Question | `--only` | Evidence |
| --- | --- | --- |
| Where are picture jumps, repeats or omissions? | `picture` | Source gaps and neighboring placements |
| Do picture and production sound align? | `sync` | Coverage, source, rate, offset and links |
| Does a cut interrupt speech? | `speech` | Word boundaries, fades, levels and spacing |
| Did selected source intervals survive in order? | `sequence` | Requires declared [beats](joins.md#draft-placements) |
| Are subtitles early or late? | `captions` | [Caption timing](captions.md) against placed speech |

Use [project storage](storage.md) or an explicit unmanaged directory with `--out`. From the skill directory, choose a command and adapt the selection. Each run writes `joins.json` under its output directory.

```sh
python3 scripts/joins.py "$PLAN" --snapshot "$TIMELINE" --project "$PROJECT_ID" --only sync
python3 scripts/joins.py "$PLAN" --snapshot "$TIMELINE" --project "$PROJECT_ID" --only speech captions
python3 scripts/joins.py "$PLAN" --project "$PROJECT_ID" --only picture sequence
```

CLI selection overrides a plan's `checks` array. Omitting both runs all checks. Only `speech` measures levels. Only `speech` and `captions` load saved transcripts.

## Inputs

- **Binding.** Keep a private plan per target. Optional `backend` (`chatcut` or `fcp`) and `timeline_id` pin the readback. Use `work_id` as the private preference scope across verified handoffs. A mismatch stops that read.
- **Final Cut Pro.** Use a fresh [FCPXML snapshot](../adapters/fcp.md#readback-and-checks) and a plan containing `{}` for first inspection. Only use trusted local originals for media measurements.
- **ChatCut.** Use the saved file in `timelines/` when current. Never prefilter it. Supply exact fps and the full asset inventory in the plan, keyed by original asset ID. Include off-screen video sources, standalone recordings with `kind: "audio"`, paths, durations, stream metadata and any known roles keyed by item ID. Use `connected_ids` for verified overlay or cutaway video items. Unclassified overlaps stay visible as risks.
- **Proposed edit.** Omit `--snapshot` and supply [draft placements](joins.md#draft-placements). Use exact rates such as `"30000/1001"` for fractional fps.
- **Source data.** Explicit `sources[id].rows` from any recognizer take priority, even an empty list. Otherwise a bound ChatCut project can supply existing transcripts independently of subtitle visibility. Use deduplicated source `start_us`, `end_us`, `text` and `precision`. Declare partial coverage with `transcript_ranges_us` as half-open pairs. For multiple audio streams, set the verified absolute ffprobe index in both `playback_audio_index` and `audio_index`. Report unverified playback.

## Results

Optionally add `--render "$FULL_MOVIE"` with a snapshot to compare full output frame count, rate, duration and audio stream presence. `--check` includes discrepancies and unavailable counts. The file must belong to the reviewed revision. These checks cannot confirm the content of the mix or picture.

Read `summary.checks` and the summary counts first. Query relevant rows locally. See [join evidence](joins.md#interpret-findings) for placement and speech details or [sampled review](review.md) only when recording a decision. Findings do not authorize edits.

Exit 2 indicates a missing declared step. Optional `--check` returns 3 for pending judgments, mapping gaps or unmeasured audio. Neither status blocks delivery. An unselected or unmeasured check provides no assurance.

## Compare snapshots

For a planned handoff, optionally save one disposable baseline. A new save replaces it. On return, compare a fresh snapshot of the same target at the same fps. Use the same source bindings. ChatCut requires the inventory plan. FCP needs a stable project UID for comparison across exports.

```sh
python3 scripts/changes.py save "$BEFORE" --project "$PROJECT_ID" --plan "$PLAN"
python3 scripts/changes.py compare "$CURRENT" --project "$PROJECT_ID" --plan "$PLAN"
```

Ranges are zero-based half-open layer indexes in readback order. Inspect structure changes, ambiguous matches and mapping gaps against fresh editor state. The comparison covers observed placement, timing and selected audio fields, plus FCP title and caption text. It cannot establish authorship, effects, every link or rendering equivalence. An empty result gives no permission to overwrite. If the baseline expired, continue from current state.
