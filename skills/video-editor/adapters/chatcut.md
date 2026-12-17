# ChatCut Desktop adapter

[Load the host helpers](../references/host.md) with `useChatCut = true` before the first call. Use this wrapper for every Desktop operation, including read-only discovery. It blocks account memory and filters the separate memory index.

```javascript
const desktop = eval(load("video-editor/desktop"));
const result = await desktop("read_project", {projectId});
```

Discover current `chatcut_desktop` signatures as needed. Pass short tool names and supported arguments. Consult an individual guide under `~/.agents/skills/chatcut-*/SKILL.md` only for a tool or specialist operation that needs it. Keep footage viewing in the [native reader](../references/native-audio.md).

## Project and media

- Bind the requested or previously selected project and timeline. Otherwise inspect the active target. Create a project only for a new edit that needs one. Pass `projectId` and `timelineId` explicitly where supported. Never write saved project JSON directly.
- Resolve dragged originals by identity and path. Use `browse_assets`, `inspect_asset` or `pull_asset` to find existing media. Use `push_asset` only for missing originals. Respect offline limits on import and transcription. Keep proxies and renders out of the media pool. Store project asset IDs separately from reusable source notes.
- To read existing source transcripts, call `eval(load("video-editor/transcript"))({projectId, assetId, start_us, end_us})`. Keep large responses in tool storage. The reader returns source rows, precision and requested ranges. Empty rows do not establish silence. Reuse corrections, follow pending jobs with `track_progress` and avoid starting recognition for routine reads.

## Timeline operations

Use `read_script` and `apply_script` for transcript edits, `edit_item`, `split_item` and the relevant track, link or caption tools for timeline changes. Read affected items, source trims, speed, links and neighboring layers before writing. Keep source microseconds distinct from integer project frames. Check tool-specific units for `find_transcript`.

For a single frame use `inspect_asset` with source times or `preview_timeline` with the timeline viewer. For the composed result request a fresh preview over `[fromFrame,toFrame)` up to 60 seconds. Read its returned path with `review:true`. Add the actual render start frame to `round(render_seconds * project_fps)`. Refresh after edits.

For [scripted checks](../references/checks.md), use a complete current snapshot. An item or range summary cannot establish whole-timeline coverage.
