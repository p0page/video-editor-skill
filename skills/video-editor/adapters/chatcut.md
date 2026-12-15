# ChatCut Desktop adapter

In functions.exec initialize the adapter before the first project call. Use the returned MCP result for the task. Keep this adapter in front of every ChatCut call, including discovery of projects, editing, transcripts, rendering and delivery.

```javascript
const adapter = await tools.exec_command({cmd: 'cat "${CODEX_HOME:-$HOME/.codex}/skills/video-editor/adapters/desktop.js"'});
if (adapter.exit_code !== 0) throw new Error("Cannot load Desktop adapter");
store("video-editor/desktop", adapter.output);
const desktop = eval(load("video-editor/desktop"));
const result = await desktop("read_project", {projectId});
```

In later calls reuse `const desktop = eval(load("video-editor/desktop"))`. Load it again if the session resets. Use short tool names and the advertised arguments. The wrapper rejects account memory calls and removes the separate memory index before displaying or storing results. Do not use account memory through another API or the UI. If a memory prompt appears elsewhere, ignore it. Editor project data remains authoritative for placements, media and settings.

Discover relevant chatcut_desktop tools and current signatures, including new tools. Read an applicable official guide under ~/.agents/skills/chatcut-*/SKILL.md when required by a tool or specialist task. Keep media reading in video-editor. Do not load the catalog.

- Use the user's target or existing conversation binding. Otherwise check the active project, distinguish a new project from continuation, and create a project only as needed. Pass projectId and timelineId explicitly. Read the relevant project, timeline and item state, including source offsets, playback rates, transitions, captions, music and link groups.
- Resolve dragged originals, match current assets by identity and path, and push_asset only missing originals with normal transcription defaults. Honor offline requirements, including cloud transcription settings. Keep proxies, renders and survey files outside the pool. Use browse_assets for usage, inspect_asset or pull_asset for sources. Keep a project-specific path-to-ID mapping outside the source notes.
- Reuse corrected transcripts. In functions.exec load adapters/chatcut.js as in the native reader guide. Call the function with {projectId, assetId, start_us, end_us}. It reads existing inspect_asset ranges, returns {provider, source_id, state, note, rows} with source start_us/end_us, text, optional speaker, precision and word/segment indexes. Keep large results in tool storage and surface only relevant lines. A future recognizer can supply the same fields. Never infer silence from empty rows. For pending speech jobs follow track_progress. Missing transcripts do not block visual work. Avoid initiating a new recognition job for routine analysis.
- For text-based cuts use read_script and apply_script where appropriate. Use edit_item, split_item and track, link and caption tools for visual work. Use find_transcript for placed phrase timing. Check original frames via inspect_asset sourceTimes in microseconds, timeline frames via preview_timeline viewer.
- Review actual composition using preview_timeline timeline/transcript, viewer and sound measurements as needed. For audiovisual joins request a fresh clip with explicit [fromFrame,toFrame), up to 60 seconds. Use the native reader with review:true on the returned clip path for a short interval. Timeline frame = actual render start + round(render seconds × project fps). Invalidate rendered observations after edits. Skip unnecessary re-encoding of compatible previews.

For a join audit, import `plan` from `adapters/chatcut_plan.py` with the adapter directory on the Python import path. Pass project fps, source metadata keyed by asset ID, visible video placements, audible original-sound placements and the planned beats. Pass incoming picture item IDs requiring a context check in `review_ids`. Retain known audio roles through the optional roles mapping from item ID to dialogue or ambient. Use fresh editor data after writing. Select the actual foreground sequence and original audio in timeline order, excluding disabled items, music and effects. Resolve overlaps, track mute, speed and transition semantics in the editor. For unsupported mappings use the rendered composition and report the gap. Inspect item/link capabilities before offsetting sound for a J-cut or L-cut. Keep sync within each shot and verify captions against the new sound placement.
