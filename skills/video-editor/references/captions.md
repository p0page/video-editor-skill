# Caption timing

Run the [local checker](checks.md) with `--only captions` for a read-only comparison. It uses independent original-source transcripts projected onto the placed sound. It never starts recognition or changes captions.

## Choose the input

- **Final Cut Pro.** Use a [current snapshot](../adapters/fcp.md#readback-and-checks). Select dialogue titles explicitly. Attach independent transcript rows to the placed source audio.

- **Saved ChatCut timeline.** Use its current file under `timelines/`. The adapter follows the bound caption resource and ignores supplied cards. Disabled captions and empty tracks can yield no caption report.
- **Detached timeline.** Page through `read_captions` for the same project, timeline and revision. Collect all visible cards using displayed text and timeline microseconds. Set `complete` only after the last page. Refresh the live revision independently and pass it with `--caption-revision "$REVISION"`. A missing or mismatched revision leaves a gap. Include source rows in the inventory.
- **Draft.** Supply the cards array as `captions` alongside the proposed placements. Never reuse draft cards as live evidence.

Example fields to add to a detached plan:

```json
{
  "caption_snapshot": {
    "timeline_id": "cut", "revision": "r1", "complete": true,
    "cards": [{"track":"sub","id":"c1","start_us":1200000,"end_us":2000000,"text":"Ready?"}]
  },
  "sources": {
    "mic": {"kind":"audio","source_id":"mic","rows":[
      {"start_us":200000,"end_us":1000000,"text":"Ready","precision":"word"}
    ]}
  }
}
```

## Read the evidence

Inspect `summary.captions`, then `captions.gaps`, `captions.groups` and individual `captions.cards` as needed. Positive `delta_us` means the caption starts or ends late. Compare successive deltas for drift. A reading hold can affect just one edge. The default `caption_threshold_us` of 500000 prioritizes review without authorizing retiming.

Matching includes separate narration and unknown audio. Mark known music or ambience as `ambient`. Complete tokens can span a blade edit when track, role, source, stream, rate and time mapping remain continuous. Matching normalizes case, spacing and punctuation. Repeated phrases, short or rewritten text, translation, missing transcripts and edits across discontinuities can remain unresolved. Segment timing is coarse. Use composed sound for audible timing when uncertainty matters.

Other editors can call `captions.audit(cards, sound, transcripts, fps, duration)` with normalized placements, source IDs mapped to transcript rows, exact fps and timeline duration in frames.
