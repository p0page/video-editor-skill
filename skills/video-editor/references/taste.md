# Editorial defaults

Run from the skill directory. This private store lives outside the checkout at `~/Library/Application Support/video-editor/preferences/rules.json`. It is independent of ChatCut, proxy cleanup and source observations. Do not publish it, send it to another service or put personal rules into public instructions.

## Read before editing

`python3 scripts/taste.py read --project "$PROJECT_ID"` returns confirmed preferences and workflow agreements for that exact project first, then all non-project defaults. Omit `--project` if unknown to see only non-project defaults. Treat an unreadable store as unavailable and preserve it.

Judge each entry by its text, free-form `tags` and the intended edit. A short vertical cut and a long film can share footage without sharing pacing. Tags are hints. Decide which guidance applies even when labels differ. The current request takes priority, followed by relevant project instructions and then other relevant defaults. A preference never grants new authority.

## Types

- `preference` describes the desired result, style or content.
- `workflow` records instructions about the process, approval or delivery.
- `technique` describes an optional way to achieve a result. Read separately with `python3 scripts/taste.py read --type technique` and the same project option when useful. It never requires a check or grants permission.

Split mixed statements without expanding their scope. Keep user requirements in the default read.

## Checkpoint

When direct feedback warrants a checkpoint, use `python3 scripts/taste.py review` with the same project option. Completion and export alone do not trigger it. Look for a repeatable editorial choice that would change a later edit. Compare with confirmed, rejected and pending entries. Skip duplicates, temporary constraints and guesses based only on silence, export, approval of one result or the model's own choices. Do not compare timeline snapshots or infer preferences from manual edits.

- No new evidence is a normal result. Make no write and do not interrupt delivery.
- A plausible inference from feedback may be saved with `suggest` and a short reason. It stays out of editing until explicitly confirmed. Never turn a single example into a universal rule. Do not re-propose a rejected idea in different words.
- Use `add` for a stated ongoing preference or an explicitly requested project instruction. Limit a one-project rule to its project. Ordinary one-off requests can stay in the current brief. For a correction use the exact ID from the scoped read or review. Mention any changes briefly, distinguishing candidates from active rules.
- If a checkpoint already covered this feedback, skip it on export.

When adding, suggesting or correcting an entry, reuse tags already visible in relevant entries when they fit. Create a new label when needed. Use short labels for the scene or editing subject, for example `["interview", "vertical", "captions"]`. Use `[]` for untagged guidance. Skip a separate tag lookup. Use `project` for project limits.

## Commands

Pipe one JSON object on stdin to `python3 scripts/taste.py suggest` or `add`. Use `type`, `tags` (a list of strings), `text` (concise guidance), `evidence` (short attribution) and optionally `project`. Keep private content out of shell arguments. Do not store transcript extracts, raw conversations or media paths.

Use `python3 scripts/taste.py confirm ID` for an explicitly endorsed candidate, `reject ID` to deactivate and suppress it, or `forget ID` to remove it at the user's request. `correct ID` reads the full replacement object on stdin, requires the same project scope and activates the correction. Omitted type and tags are preserved. Check the returned status and reread the matching scope. Repeated additions return the existing status without promoting entries.

Older `genre` and `topic` values become tags. Legacy CLI flags are accepted with a warning and no longer filter entries.

Use only the local store and the current user's feedback. A missing rule, empty file, conflict, checkpoint or export never triggers a ChatCut memory lookup or write. For a separately requested migration, use user-provided entries with their original scope. Do not re-enable account memory tools.
