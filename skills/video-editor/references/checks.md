# Local editing checks

Select only the evidence needed. For a direct edit or an audiovisual judgment, skip this tool if it adds nothing.

| Question | `--only` | Evidence |
| --- | --- | --- |
| Where are picture jumps, repeats or omissions? | `picture` | Source gaps and neighboring placements |
| Do picture and production sound align? | `sync` | Coverage, source, rate, offset and links |
| Does a cut interrupt speech? | `speech` | Word boundaries, fades, levels and spacing |
| Did selected source intervals survive in order? | `story` | Requires declared [beats](joins.md#draft-placements) |
| Are subtitles early or late? | `captions` | [Caption timing](captions.md) against placed speech |

Use a private project work folder. From the skill directory, choose a command and adapt the selection. Each run writes `joins.json` under its output directory.

```sh
python3 scripts/joins.py "$PLAN" --snapshot "$TIMELINE" --out "$OUT" --only sync
python3 scripts/joins.py "$PLAN" --snapshot "$TIMELINE" --out "$OUT" --only speech captions
python3 scripts/joins.py "$PLAN" --out "$DRAFT" --only picture story
```

CLI selection overrides a plan's `checks` array. Omitting both runs all checks. Only `speech` measures levels. Only `speech` and `captions` load saved transcripts.

## Inputs

- **Current edit.** Use complete timeline JSON matching the live revision, including ID, duration, tracks, relations and every item collection. For ChatCut, use the saved file in `timelines/` when current. Never prefilter it. Supply exact fps and the full asset inventory in the plan, keyed by original asset ID. Include off-screen video sources, standalone recordings with `kind: "audio"`, paths, durations, stream metadata and any known roles keyed by item ID.
- **Proposed edit.** Omit `--snapshot` and supply [draft placements](joins.md#draft-placements). Use exact rates such as `"30000/1001"` for fractional fps.
- **Source data.** Explicit `sources[id].rows` from any recognizer take priority, even an empty list. Otherwise a bound ChatCut project can supply existing transcripts independently of subtitle visibility. Use deduplicated source `start_us`, `end_us`, `text` and `precision`. Declare partial coverage with `transcript_ranges_us` as half-open pairs. For multiple audio streams, set the verified absolute ffprobe index in both `playback_audio_index` and `audio_index`. Report unverified playback.

## Results

Read `summary.checks` and the summary counts first. Query relevant rows locally. See [join evidence](joins.md#interpret-findings) for placement and speech details or [sampled review](review.md) only when recording a decision. Findings do not authorize edits.

Exit 2 indicates a missing declared step. Optional `--check` returns 3 for pending judgments, mapping gaps or unmeasured audio. Neither status blocks delivery. An unselected or unmeasured check provides no assurance.
