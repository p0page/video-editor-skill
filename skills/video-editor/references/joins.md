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
    "a": {"path": "/path/original.mov", "report": "/path/survey.json",
          "rows": [{"start_us": 200000, "end_us": 600000, "text": "Ready?"}]}
  },
  "picture": [{"source": "a", "frame": 0, "frames": 90, "in_us": 0}],
  "sound": [{"source": "a", "frame": 0, "frames": 90, "in_us": 0,
             "fade_in": 1, "fade_out": 2, "gain_db": -2, "role": "dialogue"}],
  "beats": [{"name": "prompt and nod", "within": [0,90],
             "steps": [["sound","a",200000,600000],["picture","a",950000,1600000]]}]
}
```

Use survey report paths for contact sheets and transcript adapter rows for word checks. Omit unavailable fields. Use actual constant rate as `rate` (default 1), actual fade lengths in project frames and `role` of dialogue or ambient whenever known. A dialogue clip without overlapping words requires review. Unknown roles are still scanned. Model the important source intervals of each selected exchange as ordered steps. A step must be covered in full within the intended scene. Keep these independently of the draft trims and carry them through to the live audit. Update scene frame bounds after ripple edits. A repeated shot in the intro cannot substitute for a missing action later.

From the skill directory run:

```sh
python3 scripts/joins.py "$PLAN" --out "$OUT" --sheets
python3 scripts/joins.py "$PLAN" --out "$OUT" --check
```

Read the summary first. Query relevant records in `$OUT/joins.json` locally. Keep the complete report, level cache and image sheets outside the repository. The audit never writes to the editor.

1. In `picture`, each zero-based `join_row` in a `join_sheet` shows two retained samples on either side (teal outgoing, blue incoming). Each `row_pair` in a gap `sheet` reads left to right across two rows. First and last cells are retained (teal), six middle cells sample discarded source time (orange). Use sample_us and join_samples_us for source timing. For a return after a cutaway, check what the intervening shot actually explains. Review sheets in small batches. Follow `inspect_source`, `inspect_join`, missing samples, repeats and ambiguities into the original. Samples can miss a quick action. Trace cross-file reactions even without a same-source omission. Add newly discovered dependencies to beats and rerun. Restore the causal span and merge adjacent continuous ranges when possible. Compress idle time only after preserving the action.
2. Check `sound` on both sides, including the first and last edge. `review_frames` prioritizes listening. Read kept_text on both sides as a continuous sentence, then contrast outside_text and check speaker turns even when the words were cut cleanly. Distinguish foreground speech, background media and poor alignment. Check sentence endings, intonation, breath, laughter and the next onset. A 100 ms margin is a warning threshold. Never append a fixed pad. Local 20 ms RMS and gain changes are hints, not voice detection or rendered loudness. `candidates` suggest nearby frame shifts outside known words. Positive shifts move later. Verify meaning, source bounds, fades and sync before applying. If no clean pause fits, keep the whole turn or change the cut. Where supported, let natural sound continue over a cutaway or introduce the next sound early. Avoid overlapping intelligible lines. Missing words or measurements are unknowns.
3. Fix risks first. For intentional omissions and retained word-edge exceptions, record a short evidence-based reason keyed by the corresponding `pending` ID in the plan's `decisions` object. Match IDs programmatically by frame and kind. Inspect each case, never bulk-clear alerts. Rerun with `--check`. Exit 2 means a required step is missing. Exit 3 means pending decisions or unmeasured audio. A note cannot exempt a missing step. IDs describe the analyzed evidence. Discard notes when sources, context or timing change. A clean report only certifies the checks performed.
4. Rebuild from the actual timeline after writing. Render priority joins with head and tail context, especially corrected dialogue, unexplained reactions, noise jumps, overlaps or sound bridges. Use native listening on the mix where it matters most. After a repair refresh the affected placements, neighbors and preview once more. If a problem persists or listening runs out, leave it explicitly unresolved with a timestamp. Do not claim a full listen or an approved cut from a structural pass.
