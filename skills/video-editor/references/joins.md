# Picture, sound and sequence evidence

## Draft placements

For [local checks](checks.md) on a proposed edit, supply original asset IDs, integer timeline frames and half-open source microseconds. Include neighboring placements for local revisions.

```json
{
  "fps": 30,
  "sources": {
    "a": {"path": "/path/original.mov", "duration_us": 3000000,
          "rows": [{"start_us": 200000, "end_us": 600000, "text": "Ready?", "precision": "word"}]}
  },
  "picture": [{"source": "a", "frame": 0, "frames": 90, "in_us": 0}],
  "sound": [{"source": "a", "frame": 0, "frames": 90, "in_us": 0,
             "track": "mic", "rate": 1, "fade_in": 1, "fade_out": 2, "gain_db": -2, "role": "dialogue"}],
  "beats": [{"name": "prompt and nod", "within": [0,90],
             "steps": [["sound","a",200000,600000],["picture","a",950000,1600000]]}]
}
```

Include separate recordings in `additional_sound`. Preserve track identity, actual rates, gain and fades in frames. Mark known sound roles as `dialogue` or `ambient`. Use `review_context: true` for a specific incoming shot, or `review_ids` with actual item IDs on readback.

For `sequence`, describe at least two source intervals in intended order per beat and a timeline frame window. Keep the intervals independent of proposed trims. Refresh the window after ripple edits. Any enabled recording can supply a sound step. The checker looks for full coverage of each interval on the named source and medium. It maps source times through trims and speed, then takes the earliest matching start frame at or after the previous start in the window. Overlaps and equal starts are allowed. Adjacent cuts with a continuous source mapping count together. A missing, shortened, out-of-window or out-of-order step appears in `missing_steps` (zero-based). With no declared beats the result is `not_assessed`. This does not verify visibility, audibility or meaning.

## Interpret findings

- **Picture and sequence.** Inspect `picture`, `missing_steps` and relevant `native_windows`. If a reaction lacks context, check the omitted source and neighboring takes for its cause. Structural coverage cannot establish meaning or intent. Use `--sheets` only for offline inspection with an existing [survey](survey.md).
- **Sync.** Inspect `sync`, `mapping_gaps` and `layers`. Production sync compares original-source times over shared timeline intervals and excludes standalone recordings. Compare offsets across sources only when their clocks align. Split edits, cutaways and intentional silence can explain mismatches.
- **Speech.** Each track is checked separately, including standalone items marked `dialogue`. Only `precision: "word"` supports word-edge warnings. Coarser intervals can yield `segment_overlap`. RMS and nearby frame candidates are hints. For questions about fades, ducking or overlapping recordings, listen to the composed mix.
- **Follow-up.** `native_windows` refer to originals. `preview_windows` refer to timeline frames. Use the [native reader](native-audio.md) or [record a sampled decision](review.md) when useful.
