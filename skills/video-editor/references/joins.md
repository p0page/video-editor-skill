# Join review

## Plan from the audience's point of view

For an important exchange, identify what makes it understandable to a viewer. Ask what a viewer without the source footage would think happened. A laugh needs a setup, a verdict needs a trial, and a reply can depend on an off-camera voice. Preserve only the beats needed for the chosen story. Intentional reveals and standalone montage shots can work without a visible cause.

Inspect the cut in timeline order first. When a hand, object, facial expression or conversation changes inexplicably, trace back through the omitted interval to the last understandable state. Widen the search until the causal action is clear or the available footage runs out. Check neighboring files, other angles and sound bridges. Follow forward until the reaction lands. Use inexpensive silent frames across the gap, then denser native frames near the trigger and response. A transcript gap can contain the main event. If the cause cannot be established, prefer keeping the continuous exchange, substituting a self-contained shot or dropping the orphaned reaction. Never invent a cause by pairing unrelated takes.

## Local audit

Use a private project work folder. For a draft, build one JSON plan for the proposed picture and production sound. Include adjacent placements for local revisions. Analyze parallel sound lanes separately and verify the actual composite. Use original IDs, integer project frames and half-open source microseconds. Supply exact fps, e.g. "30000/1001". Example with a spoken prompt and a visible response:

```json
{
  "fps": 30,
  "sources": {
    "a": {"path": "/path/original.mov", "duration_us": 3000000,
          "rows": [{"start_us": 200000, "end_us": 600000, "text": "Ready?", "precision": "word"}]}
  },
  "picture": [{"source": "a", "frame": 0, "frames": 90, "in_us": 0}],
  "sound": [{"source": "a", "frame": 0, "frames": 90, "in_us": 0,
             "fade_in": 1, "fade_out": 2, "gain_db": -2, "role": "dialogue"}],
  "beats": [{"name": "prompt and nod", "within": [0,90],
             "steps": [["sound","a",200000,600000],["picture","a",950000,1600000]]}]
}
```

Use actual rates, gain, fade lengths in frames and source durations. Preserve transcript precision. Only explicit `precision: "word"` supports word-edge warnings. A sentence or unknown interval crossing a cut yields `segment_overlap`. Set optional sound roles to `dialogue` or `ambient` when known. Mark an incoming shot `review_context: true` when the viewer may need more context.

Use `beats` for the essential steps of a selected exchange. Keep them independent of proposed trims and update scene bounds after ripple edits. A step checks source coverage within that scene, independent of gain, fade or role changes. Verify the actual sound separately. No declared steps means story coverage was not assessed. A structural match cannot establish narrative completeness.

## Draft and actual timeline

From the skill directory, keep inputs and outputs in a private work folder. For readback the plan only needs fps and the full asset inventory under `sources`, plus applicable beats, roles, review_ids and decisions. Follow the [adapter](../adapters/chatcut.md#timeline-readback). Never prefilter the editor snapshot.

```sh
python3 scripts/joins.py "$PLAN" --out "$DRAFT"
python3 scripts/joins.py "$PLAN" --snapshot "$TIMELINE" --out "$OUT"
python3 scripts/joins.py "$PLAN" --snapshot "$TIMELINE" --out "$OUT" --check
```

Read the summary first. Query relevant rows of `joins.json` locally. Exit 2 means a declared step is missing. With `--check`, exit 3 means pending judgments, mapping gaps or unmeasured audio. A draft explanation cannot clear a live finding. A clean structural pass says nothing about unexamined moments.

- Inspect `mapping_gaps`, `layers`, `sync` and `missing_steps`. Even a completely absent lane is checked. Each sync entry compares coverage, source, rate, source time and available links over a half-open timeline interval. Compare offsets across different sources only when their clocks are known to match. Verify split edits, other recordings, cutaways and silent sections in context. Repair unintended mismatches and restore correct links.
- Use `native_windows` for original evidence. Follow through a missing trigger or unexplained reaction even without a warning. Use `--sheets` only for explicit offline inspection with existing surveys.
- Check retained and omitted speech, breath, speaker changes, overlaps and fades. RMS levels and nearby candidates are hints. Verify words, meaning, delivery and source bounds before adjusting a cut. Listen to the mix where source levels cannot settle the question.
- Use `preview_windows` to prioritize rendered checks. Each suggested range includes nearby context and the corresponding pending IDs. Adjust windows for the actual scene and host budget. Re-read current placements and render again after changes.

## Recording review

In a draft, a specific written reason keyed by pending ID in `decisions` records an explanation only. On readback use a fresh ChatCut clip and the [native reader](native-audio.md). Pass the actual timeline ID, actual render start and the IDs being inspected. Here `start_us` and `end_us` are relative to that clip.

```javascript
const receipt = await eval(load("video-editor/watch"))({
  path: clipPath, start_us, end_us, listen: true, review: true,
  preview: {timeline_id: timelineId, from_frame: actualRenderStart, ids: window.ids}
});
store("video-editor/current-review", receipt);
```

After inspecting the result, supply `decisions[id] = {reason, receipt}` for each individually justified exception. The reason should state what you observed and why the edit works. Reuse a receipt only for the IDs and samples it covers. Check delivered timestamps against the output. Never manufacture receipts or bulk-clear alerts.

A review requires nearby pictures bracketing the cut where possible. Sync, spacing and speech also require sound at the boundary. The receipt records sampled coverage only. It cannot prove continuous viewing or a correct interpretation. A changed local edit, source or mix invalidates related IDs. If a preview is unavailable, silent or truncated, report outstanding timestamps and actual coverage. Use the current project state for any correction.

## Caption timing

Run the same snapshot command after caption creation or import, after edits under captions and before delivery. With a current saved timeline under the project's `timelines/`, the ChatCut adapter follows its bound caption resource and visible tracks. It reads saved source transcripts when `sources[id].rows` is absent. No recognition job or caption write occurs. Disabled captions and empty tracks need no pass. Missing resources or unsupported clocks appear in `captions.gaps` and cause `--check` to return 3 unless a missing step takes precedence.

For detached snapshots supply a fresh `caption_snapshot` in the input plan. Use the current timeline ID and all visible cards in timeline microseconds. Include source rows in the inventory. Drafts can supply the same array directly as `captions`. Never reuse draft cards as a readback.

```json
{
  "caption_snapshot": {
    "timeline_id": "cut",
    "cards": [{"track":"sub","id":"c1","start_us":1200000,"end_us":2000000,"text":"Ready?"}]
  },
  "sources": {
    "mic": {"kind":"audio","source_id":"mic","rows":[
      {"start_us":200000,"end_us":1000000,"text":"Ready","precision":"word"}
    ]}
  }
}
```

**Replacing the recognizer.** Populate the existing `sources[id].rows` contract for each source from any provider. Supply independent original-source microseconds for the placed ranges, deduplicated, with text and explicit precision. Even an empty list disables saved-transcript fallback for that source. Use segment precision when word times are unavailable. Supply corrected source rows when available. A partial transcript limits uniqueness to the supplied ranges. To replace the editor too, call `captions.audit(cards, sound, transcripts, fps, duration)` with normalized sound placements, a source-ID-to-rows mapping, exact fps and timeline duration in frames.

Read `summary.captions` first. Inspect `captions.groups` for successive early or late cards and `captions.cards` for specific IDs and times. Each `delta_us` is caption minus mapped speech at the start and end. Positive means late. Compare first and last deltas for drift. A single edge may reflect a reading hold. The default `caption_threshold_us` of 500000 in the plan prioritizes review only. Word-level offsets, same-track overlaps, invalid ranges and intervals without mapped audio are observations. They do not automatically fail the edit or authorize retiming.

The checker projects complete tokens through each enabled constant-rate sound placement, including separate narration. Mark known music or ambience as `ambient` to exclude it from speech matching. Match text exactly after case, punctuation and spacing normalization within one placement. Repetitions, order conflicts, short or rewritten text, cross-cut sentences and missing transcripts can remain unresolved. Segment matches provide coarse timing only. Report coverage limits. Check suspect passages in the composed preview, including any muted layers, recording changes, effects or incorrect ASR timing. A clean report cannot establish audible sync.
