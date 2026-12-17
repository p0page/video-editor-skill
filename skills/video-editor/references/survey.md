# Local survey and resume

Use the same [project ID](storage.md) across turns. Supply only selected original videos, as absolute arguments or a JSON list of paths or objects with path. For an updated batch retain the full inventory, or choose a new output directory for additions. An index represents its most recent input list. Preserve existing work directories across conversations.

Run from the skill directory with absolute paths in INVENTORY. Use `--out` instead of `--project` only for a separate unmanaged directory.

```sh
python3 scripts/survey.py scan --inventory "$INVENTORY" --project "$PROJECT_ID"
OUT="$(python3 scripts/storage.py path --project "$PROJECT_ID")"
python3 scripts/overview.py "$OUT/index.json"
python3 scripts/overview.py "$OUT/index.json" --status
```

On resume use `python3 scripts/overview.py "$OUT/index.json" --find "phrase"` for a literal search of saved notes. sample_bounds_us refers to the first and last sampled frames, not continuous viewing. Use only matching sources for a focused follow-up. If an existing inventory changed, rescan before querying.

Inspect any errors. The scanner uses FFmpeg and ffprobe, including installed ChatCut helpers when available. It reuses a complete existing proxy set or scans the original locally without generating new proxies. It samples endpoints and a duration-based grid, adds shot representatives, both sides of probable cuts, sub-threshold local motion peaks and abrupt sound-level rises. Proxy seams are separate review points. These are heuristics. Sound events do not identify specific sounds.

- The status command lists missing zero-based [sheet,row] pairs. Read overview.json in tool storage. View a few indicated sheet files per batch. Each row is ordered left to right and spans up to 45 seconds. Its index maps into index.json. Its four times_us are sparse observations. Save an array of short factual descriptions in row order with `python3 scripts/overview.py "$OUT/index.json" --record 0` via stdin, starting at the indicated zero-based sheet. Use null for unseen rows. Do not mark a whole video heard or continuously watched.
- For a source, use the report path from index.json. Run `python3 scripts/survey.py next "$REPORT"` to read cached notes and next unseen detail page. For targeted checks read the report's pages containing the relevant times_us. A detail page has up to 16 cells in row order with reasons, empty trailing cells are padding. motion and sound_events entries are [start_us,end_us,peak_us,score], with scene change or dB rise as the score. Check seams_us and cuts_us separately. Reuse saved observations. Do not feed all detail pages to the model at once.
- Pipe JSON to `python3 scripts/survey.py note "$REPORT"` to record further evidence. Example schema: {"text":"brief observation","pages":[0],"frames_us":[1500000],"heard_us":[[1200000,2400000]]}. Omit unobserved fields. pages indexes only fully viewed detail pages, frames_us are additional actual source points, heard_us are half-open audible intervals. Record model when known. Do not mix transcript claims into listening evidence.
- Media-derived observations persist under ~/Library/Application Support/video-editor/observations by source identity and survey version, independent of the proxy cache. Replacing or moving the source triggers a new scan. Changes to timeline or transcript require fresh editor data. No model notes are inferred by the scanner.
