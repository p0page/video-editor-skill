# Join review

## Plan from the audience's point of view

Before trimming, name the trigger, action, reaction and resolution of each meaningful exchange. Ask what a viewer without the source footage would think happened. A laugh needs a setup, a verdict needs a trial, and a reply can depend on an off-camera voice. Preserve only the beats needed for the chosen story. Intentional reveals and standalone montage shots can work without a visible cause.

Inspect the cut in timeline order first. When a hand, object, facial expression or conversation changes inexplicably, trace back through the omitted interval to the last understandable state. Widen the search until the causal action is clear or the available footage runs out. Check neighboring files, other angles and sound bridges. Follow forward until the reaction lands. Use inexpensive silent frames across the gap, then denser native frames near the trigger and response. A transcript gap can contain the main event. If the cause cannot be established, prefer keeping the continuous exchange, substituting a self-contained shot or dropping the orphaned reaction. Never invent a cause by pairing unrelated takes.

## Local audit

Use a private project work folder. Build one JSON plan for a continuous sequence of visible shots and its audible production sound. Include adjacent placements for local revisions. Analyze parallel sound lanes separately and verify the actual composite. Use original IDs, integer project frames and half-open source microseconds. Supply exact fps, e.g. "30000/1001". Example with a spoken prompt and a visible response:

```json
{
  "fps": 30,
  "sources": {
    "a": {"path": "/path/original.mov", "duration_us": 3000000,
          "rows": [{"start_us": 200000, "end_us": 600000, "text": "Ready?"}]}
  },
  "picture": [{"source": "a", "frame": 0, "frames": 90, "in_us": 0}],
  "sound": [{"source": "a", "frame": 0, "frames": 90, "in_us": 0,
             "fade_in": 1, "fade_out": 2, "gain_db": -2, "role": "dialogue"}],
  "beats": [{"name": "prompt and nod", "within": [0,90],
             "steps": [["sound","a",200000,600000],["picture","a",950000,1600000]]}]
}
```

Supply original durations from records.py and transcript adapter rows for word checks. Put `review_context: true` on an incoming picture placement when a reaction or continuity change needs tracing. Carry this flag to its matching placement after writing. Omit unavailable fields. Use actual constant rate as `rate` (default 1), actual fade lengths in project frames and `role` of dialogue or ambient whenever known. A dialogue clip without overlapping words requires review. Unknown roles are still scanned. Model the important source intervals of each selected exchange as ordered steps. A step must be covered in full within the intended scene. Keep these independently of the draft trims and carry them through to the live audit. Update scene frame bounds after ripple edits. A repeated shot in the intro cannot substitute for a missing action later.

From the skill directory run:

```sh
python3 scripts/joins.py "$PLAN" --out "$OUT"
python3 scripts/joins.py "$PLAN" --out "$OUT" --check
```

Read the summary first. Query relevant records in `$OUT/joins.json` locally. Keep the complete report, level cache and decisions outside the repository. The audit never writes to the editor.

1. Inspect `missing_steps`, `pending` and prioritized `review_frames`. The `native_windows` array gives original source IDs, half-open microsecond bounds and reasons. Resolve IDs through the plan. Verify or clamp against actual duration, then use [native viewing](native-audio.md) for the relevant ranges. Start sparse over long removed intervals and tighten around the cause and response. These are suggestions, never auto-play them. A missing step can have no timeline frame. The `picture` list still describes all omissions, including ordinary ones that need no written reason. Trace unexplained reactions even when nothing was flagged. On a return after a cutaway check what the intervening shot explains. Restore missing context, update beats and rerun. Use `--sheets` only for explicit offline inspection with preexisting survey reports.
2. Check `sound` on both sides, including the first and last edge. `review_frames` prioritizes listening. Read kept_text on both sides as a continuous sentence, then contrast outside_text and check speaker turns even when the words were cut cleanly. Distinguish foreground speech, background media and poor alignment. Check sentence endings, intonation, breath, laughter and the next onset. A 100 ms margin is a warning threshold. Never append a fixed pad. Local 20 ms RMS and gain changes are hints, not voice detection or rendered loudness. `candidates` suggest nearby frame shifts outside known words. Positive shifts move later. Verify meaning, source bounds, fades and sync before applying. If no clean pause fits, keep the whole turn or change the cut. Where supported, let natural sound continue over a cutaway or introduce the next sound early. Avoid overlapping intelligible lines. Missing words or measurements are unknowns.
3. Fix risks first. Repair unexpected timeline gaps or overlaps and verify any deliberate spacing in the editor. For flagged context or spacing risks and retained word-edge exceptions only, record a short evidence-based reason keyed by the corresponding `pending` ID in the plan's `decisions` object. Match IDs programmatically by frame and kind. Inspect each case, never bulk-clear alerts. Rerun with `--check`. Exit 2 means a required step is missing. Exit 3 means pending decisions or unmeasured audio. A note cannot exempt a missing step. IDs describe the analyzed evidence. Discard notes when sources, context or timing change. A clean report only certifies the checks performed.
4. Rebuild from the actual timeline after writing. Render priority joins with head and tail context, especially corrected dialogue, unexplained reactions, noise jumps, overlaps or sound bridges. Use native listening on the mix where it matters most. After a repair refresh the affected placements, neighbors and preview once more. If a problem persists or listening runs out, leave it explicitly unresolved with a timestamp. Do not claim a full listen or an approved cut from a structural pass.
