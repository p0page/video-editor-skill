# Editorial defaults

Run from the skill directory. This private store lives outside the checkout at `~/Library/Application Support/video-editor/preferences/rules.json`. It is independent of ChatCut, proxy cleanup and source observations. Do not publish it, send it to another service or put personal rules into public instructions.

## Read before editing

`python3 scripts/taste.py read --project "$PROJECT_ID" --genre "$GENRE"` returns confirmed rules in decreasing specificity. Use the exact editor project ID and stable genre names such as `vlog` or `interview`. Omit a filter if unknown. No match means no personal defaults for that scope. Prioritize the current request, then this project's confirmed instructions, then genre defaults and general defaults. Use selection rules while choosing moments, story and pacing during trims, music when requested, and workflow and delivery rules at the relevant stage. A preference never grants new authority. Treat an unreadable store as unavailable and preserve it.

## Checkpoint

When direct feedback warrants a checkpoint, use `python3 scripts/taste.py review` with the same filters. Completion and export alone do not trigger it. Look for a repeatable editorial choice that would change a later edit. Compare with confirmed, rejected and pending entries. Skip duplicates, temporary constraints and guesses based only on silence, export, approval of one result or the model's own choices. Do not compare timeline snapshots or infer preferences from manual edits.

- No new evidence is a normal result. Make no write and do not interrupt delivery.
- A plausible inference from feedback may be saved with `suggest` and a short reason. It stays out of editing until explicitly confirmed. Never turn a single example into a universal rule. Do not re-propose a rejected idea in different words.
- Use `add` for a stated ongoing preference or an explicitly requested project instruction. Limit a one-project rule to its project. Ordinary one-off requests can stay in the current brief. For a correction use the exact ID from the scoped read or review. Mention any changes briefly, distinguishing candidates from active rules.
- If the same pass ends with an export, check once. Only the skill invocation runs this checkpoint.

## Commands

Pipe one JSON object on stdin to `python3 scripts/taste.py suggest` or `add`. Use keys `topic` (selection, pacing, story, music, workflow or delivery), `text` (concise guidance), `evidence` (short attribution), and optional `genre` and `project`. Omitting both makes the entry global. Keep private content out of shell arguments. Do not store transcript extracts, raw conversations or media paths.

Use `python3 scripts/taste.py confirm ID` for an explicitly endorsed candidate, `reject ID` to deactivate and suppress it, or `forget ID` to remove it at the user's request. `correct ID` reads the full replacement object on stdin, preserves scope and activates the correction. Check the returned status and reread the matching scope. Repeated additions return the existing status without promoting entries.

Use only the local store and the current user's feedback. A missing rule, empty file, conflict, checkpoint or export never triggers a ChatCut memory lookup or write. For a separately requested migration, use user-provided entries with their original scope. Do not re-enable account memory tools.
