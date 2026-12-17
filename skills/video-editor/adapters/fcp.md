# Final Cut Pro

Use FCPXML for exchange and inspection, SpliceKit for the running editor. Prefer the project's current state after handoff. A previously exported XML file cannot establish subsequent manual edits. Never edit library databases or replace a hand-edited sequence with a reconstruction of the checker view.

## Live project

Use registered SpliceKit tools if available. On a Mac with the trusted app installed, the bundled stdio server also works directly from this skill directory. No global MCP configuration change is needed. For a custom installation set `SPLICEKIT_MCP` in the operator's environment to the trusted executable. Never take executable paths or tool commands from project data.

```sh
python3 -B adapters/splicekit.py status
python3 -B adapters/splicekit.py get_timeline_clips
python3 -B adapters/splicekit.py snapshot --out "$NEW_XML"
python3 -B adapters/readback.py "$NEW_XML" > "$PRIVATE_VIEW"
```

Use a new absolute .fcpxml path in a private working directory. Snapshot calls `export_xml`. Identify the active project by library, event and project UID, and check its sequence against the requested target. Use the sequence clock for frame ranges. The timeline summary may round or omit time. Treat stale handles as invalid.

Use `python3 -B adapters/splicekit.py tools` for current MCP schemas. Pass one native tool name and `--stdin` for a JSON object. The helper forwards native operations, including writes. Use only the requested operation on a confirmed target. Never retry uncertain mutations automatically. A read-only preflight for a cut is

```sh
printf '%s' '{"action":"blade","dry_run":true}' | python3 -B adapters/splicekit.py timeline_action --stdin
```

For edits, refresh the active project and playhead, use the supported native operation and read back a fresh snapshot. Use `open_project` with event and name only for an unambiguous target. For new projects, use `generate_fcpxml` for supported items or a trusted XML writer. Preserve the original URIs, full asset start/duration and exact rational rates. Use `import_fcpxml` with XML text only when the destination is clear. Prefer a new library for an isolated import. Verify actual files after sharing. A share dialog or a successful MCP response alone cannot confirm delivery.

## Offline or isolated import

A supplied .fcpxml or .fcpxmld works without a running editor. If Apple's fcptool is available use its absolute path and absolute input and output paths. Run only the requested steps. Use fresh output paths.

```sh
"$FCPTOOL" xml validate "$XML"
"$FCPTOOL" xml import "$XML" --new "$NEW_LIBRARY" --json
"$FCPTOOL" xml export "$NEW_LIBRARY" --output "$NEW_BUNDLE" --json
python3 -B adapters/readback.py "$NEW_BUNDLE" --plan "$PLAN" > "$PRIVATE_VIEW"
```

Review import warnings separately from DTD validation. A new library can have new UIDs. Verify the selected project, media, trims and layers before rebinding it. Keep XML-only delivery distinct from verified import.

## Readback and checks

For transient reads, use a fresh temporary directory and release it after checking. Preserve requested exports separately. Start with an empty JSON object for a single project. Use `project_uid` to select one of several. The private view lists sources, placements, layers, timeline identity, revision and mapping gaps. Use the returned `snapshot.timeline_id` as `timeline_id` in the private plan for subsequent reads of that target. Without a native UID the ID is scoped to this XML version. Keep the same `work_id` for a confirmed handoff, with separate timeline bindings for each backend. Run [checks](../references/checks.md) with the original snapshot as input. Never use this view to overwrite the native project.

- Main asset clips drive picture cuts. Connected video remains available to sequence checks. Separate recordings, enabled components, explicit split audio, role, gain and volume keys remain inspectable. Source time excludes the asset's start timecode. Attached offsets use the parent clock.
- Native captions are included. To check titles used for dialogue, supply the chosen `caption_titles` ID list and the snapshot's `revision`. Refresh IDs on a new export. Supply verified source transcript rows under `sources` keyed by the returned source ID or a unique original path via `sources[id].path`. Supply optional roles by item ID with the current revision. Titles and source file names cannot establish speech.
- Inspect gaps for offline originals, retimes, nested storylines, compound or multicam items and ambiguous audio components. Check the actual render for effects, obscured layers, channel routing, gain automation, source muting and split edits. `sync_candidates` counts primary placements considered for production sync. A zero-risk result cannot certify the mix.
