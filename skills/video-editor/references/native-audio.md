# Native viewing

Use Video Understanding only when media submission is appropriate. Registering a local file can upload it. On local-only tasks use local survey and editor evidence. Request sound only when the host can receive it. Use one bounded window at a time, never a concatenated reel or audio cursor.

In functions.exec load the bundled readers once per tool session. Adjust the skill directory if installed elsewhere. Load the transcript adapter only when needed.

```javascript
const home = await tools.exec_command({cmd: 'printf "%s" "${CODEX_HOME:-$HOME/.codex}/skills/video-editor"'});
if (home.exit_code !== 0 || !home.output.startsWith("/")) throw new Error("Cannot locate video-editor");
store("video-editor/dir", home.output);
for (const [key, relative] of [["native-audio-reader","scripts/native-audio.js"],["watch","scripts/native-media.js"],["transcript","adapters/chatcut.js"]]) {
  const r = await tools.exec_command({cmd:'cat "' + load("video-editor/dir") + '/' + relative + '"'});
  if (r.exit_code !== 0) throw new Error("Missing reader " + relative);
  store("video-editor/" + key, r.output);
}
```

```javascript
await eval(load("video-editor/watch"))({
  path: originalPath, start_us: 18000000, end_us: 22000000,
  fps: 3, resolution: 216, listen: true
});
```

Pass the original path and input microseconds. The reader prepares only intersecting fixed proxy parts, reuses media references, and passes local start/end to video_view. Read frame timestamps in file seconds, add the printed input_origin_us to recover source microseconds. For a stale source reference retry the affected range once. Inspect adjacent source frames for final precision.

Frames are the default. Limit a request to 24 planned frames. Use silent frames to trace actions across long gaps. For listening prefer 3–5 seconds where timing, delivery, emotion, natural sound or sync matters. The helper allows up to 24 seconds for selection and reserves at least 36 seconds for placed joins and the final mix (review:true). This is a conservative tool-session budget, not a provider limit. Do not reset it in a conversation. Failed and empty audio reads release their reservation. Do not store raw tool responses, auto-page, bypass the helper or re-emit sound. If audio is missing or the budget is spent, continue from verified visual, transcript and level evidence where sufficient. Flag judgments that require more listening. If a thread rejects further input, resume with the project/timeline IDs, inventory, survey folder and pending decisions in a clean conversation.
