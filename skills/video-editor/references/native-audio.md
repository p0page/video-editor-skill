# Native viewing

Use Video Understanding only when media submission is appropriate. Registering a local file can upload it. For local-only requests avoid registration and cloud recognition. Use [offline inspection](survey.md) and editor evidence. If native viewing is unavailable, disclose the gap before substituting a different review method. Request sound only when the host can receive it. Use one bounded window at a time, never a concatenated reel or audio cursor.

## Read and resume

To reuse observations, run `python3 scripts/records.py read --summary --inventory "$INVENTORY"` on a JSON array of original paths or objects containing `path`. This only probes metadata and reads existing notes. Keep the result in tool storage. For specific originals use `python3 scripts/records.py read "$ORIGINAL"` with optional `--find "phrase"` or `--audio-index N` for the selected original audio stream. Purely visual notes are shared. Older unbound multi-stream listening notes are counted as unverified and withheld. Keep editor-specific asset IDs and timeline choices separate. Re-probe replacements and added originals. Existing offline notes remain usable.

Choose windows and density for the question. `python3 scripts/media.py windows "$ORIGINAL"` lists possible ranges without encoding. Avoid requesting a full hour in one call. Prefer one native request per observation so images are not discarded by output limits.

For tagged HLG and PQ, review proxies and contact sheets use an SDR Rec. 709 rendition. The original remains the editing source. Use the editor and target display for grading and judging HDR highlights. A Dolby Vision record alone does not specify the transfer function. If FFmpeg lacks perceptual scaling or zscale with tonemap, report the limitation and avoid substituting an unconverted preview.

## Watch

[Load the host helpers](host.md) once per session. In `functions.exec` call the reader with an absolute path and source microseconds.

```javascript
const evidence = await eval(load("video-editor/watch"))({
  project: projectId, path: originalPath, start_us: 18000000, end_us: 22000000,
  fps: 3, resolution: 216, listen: true
});
store("video-editor/current-evidence", evidence);
```

Pass the original path and input microseconds. The reader prepares only intersecting fixed proxy parts, reuses media references, and passes local start/end to video_view. The returned timestamps already include input_origin_us. Add that offset only when reading raw file-relative labels. On multi-stream sources use the verified absolute audio_index when known. The default stream is otherwise used consistently for analysis and proxy creation. For a stale source reference retry the affected range once. Inspect adjacent source frames for final precision.

Frames are the default. Audio deduplication and budget exhaustion still allow new picture samples. Use silent frames to trace actions across long gaps. For listening prefer 3–5 seconds where timing, delivery, emotion, natural sound or sync matters. The bundled defaults allow 24 planned frames and 8 seconds of sound per call, up to 24 seconds of selection sound and 60 seconds total including placed joins and the final mix (review:true). This is a conservative tool-session budget, not a provider limit. Do not reset it in a conversation. Failed and empty audio reads release their reservation. Do not store raw tool responses, auto-page, bypass the helper or re-emit sound. If audio is missing or the budget is spent, continue from verified visual, transcript and level evidence where sufficient. Flag judgments that require more listening. If a thread rejects further input, resume with the project/timeline IDs, inventory, source notes and pending decisions in a clean conversation.

A verified host profile can supply `store("video-editor/limits", {frames:24, windowSeconds:8, selectMs:24000, totalMs:60000, maxMiB:24})` before loading the helpers. Omitted fields keep their defaults. Keep limits stable through the session. Never infer new host limits from an editorial preference or raise them to evade a failure. For an optional [sampled decision](review.md), pass the preview metadata and keep the receipt separate from source notes.

## Save a useful observation

Once the result has actually been reviewed, pipe a JSON object with `text`, `frames_us`, `heard_us` and optional `model` on stdin to `python3 scripts/records.py note "$ORIGINAL" --key "$KEY"`. Use the identity key returned before viewing. For heard intervals include the reader’s original `audio_index` (required for multi-stream sources). Keep visual-only observations separate when reusable across streams. The reader returns timestamp labels in original microseconds. Verify them against the delivered content, trimming any missing or truncated output. Each heard range is a half-open pair. Use only observed timestamps, never extrapolate continuous coverage from endpoints or treat a transcript as listening. Without reliable labels verify timestamps manually or skip the note. Do not save previews as original observations.

Save reusable facts when useful. Store neither raw media responses nor decisions to keep or discard. Look up relevant notes on resume and return to the original for uncertain details.
