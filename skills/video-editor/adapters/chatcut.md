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

## Timeline readback

Use a fresh, complete timeline JSON with its ID, duration, tracks, relations (including an empty array) and every item collection. Use the editor's full state or the corresponding local saved timeline after checking that it matches the live revision. A range summary or truncated tool response cannot establish full coverage. Never write the saved JSON directly.

Run [join review](../references/joins.md) with `--snapshot`. The adapter extracts placements itself. Provide the asset inventory keyed by ChatCut asset ID, including original videos without visible placements and standalone audio assets with `kind: "audio"`. Preserve source paths, durations, available transcript rows and stream metadata. For a scripted integration call `chatcut_plan.snapshot(fps, sources, timeline, beats=..., roles=..., review_ids=...)`. Reserve `plan()` for proposed placements. Carry over roles and context IDs by actual item ID.

The report keeps standalone audio in the mix and lists every layer, including disabled items. Inspect additional sound, overlapping tracks, ducking, effects, transitions and unsupported mappings in the composed preview. An audio asset can be a recorder, narration, music or another sound. Decide from evidence. If the stream selected in the editor is known, supply its absolute ffprobe index as `playback_audio_index` and select that `audio_index` for native reading and analysis. Otherwise report unverified multi-stream playback. Recheck captions against the actual placed sound.
