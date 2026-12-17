# Maintaining the join checker

The editing skill uses the shipping defaults. Run historical analysis, model-assisted review of the checker, threshold experiments or algorithm changes only when the user explicitly requests that development task. An edit, export, manual change, resolved warning or preference update never triggers one. Normal review of the current cut remains part of editing.

## Local audit history

Each completed `joins.audit` call, including a run with outstanding checks, can append one record to `~/Library/Application Support/video-editor/audit-history/runs.sqlite3`. The writer uses existing data. It never opens more footage, contacts a service, asks for annotations or passes historical examples into the model. It skips unavailable storage and lock contention without changing the audit result.

Recording is off by default. Set `VIDEO_EDITOR_AUDIT_HISTORY=1` in the process environment to enable it for development. To remove history, close any jobs using the database and remove only the `audit-history` directory. This leaves project reports, source notes and preference files intact.

The local SQLite table `runs` stores a sequence, Unix timestamp, hashed scope, payload digest, payload byte count and UTF-8 JSON payload. A scope represents a timeline or a draft output directory. Consecutive identical observations within that scope collapse into one entry. Returning to an earlier state after a change produces a new entry. On subsequent writes, records expire after 90 days. The newest 2,000 records fit within a combined 64 MiB payload budget. SQLite overhead is separate. An oversized record is skipped.

Schema 1 stores the checker code fingerprint, settings, fps, source placements, edge measurements, emitted risk codes, mapping and coverage counts, stream indexes, check states and available sampled preview times. Each placement is an array of source hash, timeline start frame, frame count, source in-point in microseconds, rate, gain and two fade lengths in frames. Preview samples are relative to the render start. Only receipts already attached to sampled checks are included. The history does not track every media request.

Treat these records as private. The log excludes raw IDs, source paths, transcripts, descriptions, reasons, media and preferences. Hashes allow correlation and do not guarantee anonymity. Local project reports can contain sensitive text and paths. Keep all project data, logs, and experiments outside the repository.

## Explicit development replay

Use a supplied private fixture and separate output directory. Historical measurements alone cannot reconstruct an edit. A replay may read the original media referenced by the fixture.

```sh
python3 tools/replay.py "$PLAN" --snapshot "$TIMELINE" --out "$EXPERIMENT" --tuning "$CANDIDATE"
```

Omit `--snapshot` for a draft. The candidate JSON object can override `margin_ms`, `quiet_db`, `search_ms` or `level_jump_db`. The tool writes `replay.json` and local measurement caches, never `joins.json` or audit history. It cannot approve delivery or install defaults.

A warning, exception or subsequent trim does not label a false positive or a missed error. When requested, verify examples against independent evidence, check both new and lost detections and keep uncertain cases unresolved. Changes to defaults require a separate reviewed change with regression tests.
