# Project storage

Use one stable local ID per working timeline. Reuse it across sessions. If a work has several timelines, qualify the cache ID with the editor and timeline ID. Keep the original preference scope. Avoid personal text in IDs. A one-off view without a project can use the shared proxy pool alone.

Pass `project: projectId` to the native reader and `--project "$PROJECT_ID"` to media preparation, surveys, checks and optional snapshot comparison. These operations refresh the entire workspace's last use. For editor-only edits with an existing cache ID, run `python3 scripts/storage.py path --project "$PROJECT_ID"` once to refresh it. Checking disk usage does not refresh projects. Manual edits outside the skill are invisible.

Use a temporary directory with automatic cleanup for throwaway renders, intermediate audio and XML reads. Reuse installed tools and model caches. Keep originals, editor dependencies, plans, handoffs, backups and requested outputs outside caches. Never link a timeline to a proxy or temporary file.

## Usage

Run from the skill directory. After a large job, report meaningful space use and what can be reclaimed. For a cleanup request, preview the relevant scope first. Only repeat that command with `--apply` when the user authorized deletion for that scope.

```sh
python3 scripts/storage.py status
python3 scripts/storage.py status --inspect "$OLD_BUILD"
python3 scripts/storage.py clean --project "$PROJECT_ID"
python3 scripts/storage.py clean --stale
python3 scripts/storage.py clean --proxies
```

- Status reports logical bytes. Count each pool once. Project `proxy_bytes` can overlap. The cleanup preview estimates eligible bytes and lists busy projects and leased or shared proxies. Legacy proxies without ownership are visible only at pool level.
- Project cleanup removes recognized survey sheets, indexes, measurements, reports, the optional comparison baseline and proxies unique to that project. Busy workspaces are skipped. Recently used proxies have a one-hour grace period. Retry later if needed. `--proxies` targets all recognized shared proxies across projects after that grace period.
- Opening a managed workspace sweeps analysis files after 30 days of project inactivity, at most daily. This sweep and `--stale` remove expired reports, baselines and analysis files. They preserve proxies and their live project associations.
- Status shows `proxy_priority` for 72 hours after a project’s last use. The priority window covers all registered proxies and never triggers deletion. Only when the pool would exceed 20 GiB or free space would fall below 10 GiB, evict the least recently used proxies without priority first. If more space is needed, prefer keeping the most recently used projects, then the newest reads within each project. Shared proxies inherit the most recent project activity. The current read and one-hour grace period remain protected.
- Source observations and preferences persist separately. `--inspect` only measures an external directory. Explicit `--out` directories and old builds remain outside automatic cleanup. Inspect dependencies before considering any separate removal.
