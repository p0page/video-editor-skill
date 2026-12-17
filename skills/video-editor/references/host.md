# Load the Codex helpers

In `functions.exec`, load only the requested helpers. Set `useChatCut` to true for ChatCut operations. The FCP adapter runs independently. Reload after a reset or update. The checkout may live anywhere. Use only a trusted installation. For a custom location use the absolute directory containing the active SKILL.md.

```javascript
const found = await tools.exec_command({cmd:
  'for d in "$HOME/.agents/skills/video-editor" "${CODEX_HOME:-$HOME/.codex}/skills/video-editor"; do if [ -f "$d/SKILL.md" ]; then (cd -P "${d%/*}" && printf "%s/video-editor\\n" "$PWD"); fi; done'});
const dirs = [...new Set(found.output.trim().split("\n"))];
if (found.exit_code !== 0 || dirs.length !== 1 || !dirs[0].startsWith("/"))
  throw new Error("Expected a single video-editor installation. Check both skill locations.");
const dir = dirs[0];
const quote = s => "'" + s.replaceAll("'", "'\\''") + "'";
const useChatCut = false;
const entries = [["native-audio-reader","scripts/native-audio.js"],["watch","scripts/native-media.js"]];
if (useChatCut) entries.push(["desktop","adapters/desktop.js"],["transcript","adapters/chatcut.js"]);
const loaded = [];
for (const [key, file] of entries) {
  const r = await tools.exec_command({cmd:"cat " + quote(dir + "/" + file)});
  if (r.exit_code !== 0 || !r.output) throw new Error("Missing reader " + file);
  loaded.push([key, r.output]);
}
store("video-editor/dir", dir);
store("video-editor/useChatCut", useChatCut);
for (const [key, code] of loaded) store("video-editor/" + key, code);
```
