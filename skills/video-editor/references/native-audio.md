# Native viewing

Use Video Understanding only when media submission is appropriate. Registering a local file can upload it. For local-only requests avoid registration and cloud recognition. Use [offline inspection](survey.md) and editor evidence. If native viewing is unavailable, disclose the gap before substituting a different review method. Request sound only when the host can receive it. Use one bounded window at a time, never a concatenated reel or audio cursor.

## Read and resume

Run `python3 scripts/records.py read --summary --inventory "$INVENTORY"` on a JSON array of original paths or objects containing `path`. This only probes metadata and reads existing notes. Keep the result in tool storage. For specific originals use `python3 scripts/records.py read "$ORIGINAL"` with optional `--find "phrase"`. Keep editor-specific asset IDs and timeline choices separate. Re-probe replacements and added originals. Existing offline notes remain usable.

For an ordinary clip request a sparse silent overview across its duration, then choose closer ranges from the actual footage and transcript. For long takes use manageable consecutive overview windows across the source. `python3 scripts/media.py windows "$ORIGINAL"` lists possible ranges without encoding. Avoid requesting a full hour in one call. Review quiet spans, proxy seams and uncertainty around reactions. Prefer one native request per observation so images are not discarded by output limits.

## Watch

In functions.exec load the bundled readers once per tool session. Adjust the skill directory if installed elsewhere. Load the transcript adapter only when needed.

```javascript
const home = await tools.exec_command({cmd: 'printf "%s" "${CODEX_HOME:-$HOME/.codex}/skills/video-editor"'});
if (home.exit_code !== 0 || !home.output.startsWith("/")) throw new Error("Cannot locate video-editor");
store("video-editor/dir", home.output);
for (const [key, relative] of [["desktop","adapters/desktop.js"],["native-audio-reader","scripts/native-audio.js"],["watch","scripts/native-media.js"],["transcript","adapters/chatcut.js"]]) {
  const r = await tools.exec_command({cmd:'cat "' + load("video-editor/dir") + '/' + relative + '"'});
  if (r.exit_code !== 0) throw new Error("Missing reader " + relative);
  store("video-editor/" + key, r.output);
}
```

```javascript
const evidence = await eval(load("video-editor/watch"))({
  path: originalPath, start_us: 18000000, end_us: 22000000,
  fps: 3, resolution: 216, listen: true
});
store("video-editor/current-evidence", evidence);
```

Pass the original path and input microseconds. The reader prepares only intersecting fixed proxy parts, reuses media references, and passes local start/end to video_view. Read frame timestamps in file seconds, add the printed input_origin_us to recover source microseconds. For a stale source reference retry the affected range once. Inspect adjacent source frames for final precision.

Frames are the default. Limit a request to 24 planned frames. Use silent frames to trace actions across long gaps. For listening prefer 3–5 seconds where timing, delivery, emotion, natural sound or sync matters. The helper allows up to 24 seconds for selection and reserves at least 36 seconds for placed joins and the final mix (review:true). This is a conservative tool-session budget, not a provider limit. Do not reset it in a conversation. Failed and empty audio reads release their reservation. Do not store raw tool responses, auto-page, bypass the helper or re-emit sound. If audio is missing or the budget is spent, continue from verified visual, transcript and level evidence where sufficient. Flag judgments that require more listening. If a thread rejects further input, resume with the project/timeline IDs, inventory, source notes and pending decisions in a clean conversation.


## Save a useful observation

Once the result has actually been reviewed, pipe a JSON object with `text`, `frames_us`, `heard_us` and optional `model` on stdin to `python3 scripts/records.py note "$ORIGINAL" --key "$KEY"`. Use the identity key returned before viewing. The reader returns timestamp labels in original microseconds. Verify them against the delivered content, trimming any missing or truncated output. Each heard range is a half-open pair. Use only observed timestamps, never extrapolate continuous coverage from endpoints or treat a transcript as listening. Without reliable labels verify timestamps manually or skip the note. Do not save previews as original observations.

Log brief reusable facts as you go, including noteworthy actions you might omit. No exhaustive event catalog is required. Store neither raw media responses nor decisions to keep or discard. Look up relevant notes on resume and return to the original for uncertain details.
