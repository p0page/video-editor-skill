# video-editor-skill

A toolkit for editing local video from Codex. The model interprets picture and sound and decides how to edit. Choose [Final Cut Pro](skills/video-editor/adapters/fcp.md) with SpliceKit or [ChatCut Desktop](skills/video-editor/adapters/chatcut.md) for live editing. Inspect FCPXML and FCPXMLD offline.

- **Find a moment.** Ask the model to watch or listen to local footage without creating a project.
- **Make or revise a cut.** Work on the original media in the selected editor and continue after manual edits.
- **Investigate a problem.** Ask about a specific cut, sync issue or subtitle without running a full review.

## Install on macOS

**Give your agent this request**

> Install https://github.com/p0page/video-editor-skill for Codex on this Mac. Follow docs/installation.md through verification. Preserve existing installations and settings. Test only with the generated sample, which may be sent to Video Understanding. Do not import media or change projects. Report any steps that still need me.

**Agents should start with the [installation runbook](docs/installation.md).** It covers dependencies, per-editor checks and [recovery](docs/troubleshooting.md). Use a local macOS 13+ desktop, Git and Python 3.9+. Local media work uses FFmpeg and ffprobe. Native viewing also needs Video Understanding, image/audio input and the JavaScript tool runtime. Install only the editor you use.

For an existing environment, run these commands from a persistent parent directory. Reuse an existing checkout instead of cloning twice.

```sh
git clone https://github.com/p0page/video-editor-skill.git &&
cd video-editor-skill &&
python3 -B tools/install.py &&
python3 -B tools/doctor.py
```

The installer links just the skill. It leaves global MCP and skill settings untouched. The doctor checks local tools. Add `--backend fcp --live` to check a running bridge, `--backend chatcut` for Desktop or `--backend both` for both installations. **Finish [live verification](docs/installation.md#verify-in-codex)** before claiming the editor is ready. See [updates and removal](docs/installation.md#update-or-remove).

In a new conversation, try `$video-editor` with a local clip and ask for a suggested sequence before editing. Keep using the same editor and project for revisions.

## Native viewing and private defaults

The [native reader](skills/video-editor/references/native-audio.md) maps fixed proxy parts back to original time. It samples frames and short sound windows. A sparse pass does not guarantee continuous viewing. `records.py` reuses prior observations without requiring a scan. The editor always receives the originals.

[Editorial defaults](skills/video-editor/references/taste.md) are private to the local account. The model uses free-form tags and each rule’s text to decide which confirmed preferences and workflow agreements fit the edit. Project-specific rules stay isolated. The model can consult editing techniques separately as needed. An optional preference checkpoint can capture direct feedback. Inferences stay inactive until confirmed. There is no watcher or comparison of manual edits.

The [Desktop adapter](skills/video-editor/adapters/chatcut.md) rejects `manage_memory` calls and drops the separate `<memory>` index ChatCut may append to ordinary responses. For a client-wide block, append `"manage_memory"` to `disabled_tools` under the existing `[mcp_servers.chatcut_desktop]` in your Codex configuration. Preserve other entries and reconnect the client. This affects every Codex workflow using that server. It leaves ChatCut's own account settings unchanged. The adapter filters returned data, so the server may still generate an index internally.

## Optional offline inspection

No timeline or external recognition service is required for the following commands. Use a separate working folder for each project. Pass the current input list when refreshing the index.

```sh
out="$(mktemp -d)"
python3 skills/video-editor/scripts/survey.py scan --out "$out" /path/to/clip.mp4
python3 skills/video-editor/scripts/overview.py "$out/index.json"
```

The [survey guide](skills/video-editor/references/survey.md) describes how to review sheets, record observations and resume. Source times are microseconds. A sample can miss a short action, so review the original frames for precise edits.

## Optional cut review

[Local checks](skills/video-editor/references/checks.md) can run individually, together or be skipped. For example, `--only sync` compares production audio and picture, while `--only speech captions` focuses on dialogue and subtitle timing. No review step gates editing or export.

[Join evidence](skills/video-editor/references/joins.md) covers source gaps, declared source sequences and speech boundaries. [Caption timing](skills/video-editor/references/captions.md) uses independent timestamps from ChatCut or another recognizer. The model can [record sampled review](skills/video-editor/references/review.md) when a preview helps resolve a finding.

Join audits automatically keep a [local history of measurements](tools/README.md) for up to 90 days, 2,000 entries or 64 MiB of payloads. Set `VIDEO_EDITOR_AUDIT_HISTORY=0` to disable it. This history is separate from project reports and preferences. It adds no model requests, background jobs or output to the edit. Development analysis requires an explicit request.

## Privacy and development

- Keep footage, survey output, personal preferences and project records outside this checkout. Survey files contain images and local paths. Observations live under `~/Library/Application Support/video-editor/` and proxies under `~/Library/Caches/video-editor/` (existing installations can reuse `chatcut-native-video/`).
- Native video registration may upload the prepared media, even if the requested viewing window is short. ChatCut import can trigger cloud transcription. For local-only analysis use the local survey commands and avoid these services.
- Review `git diff --cached` before publishing. The ignore rules do not protect personal text added to a tracked source file. To enable the staged-file check in another clone, run `git config --local core.hooksPath tools` after reviewing [the hook](tools/pre-commit).
- Run `python3 -B -m unittest discover -s tests` and `node --test tests/*.test.js` from the repository root. Tests use generated input or mocks and do not touch a real project.

[MIT license](LICENSE). Final Cut Pro, SpliceKit, ChatCut and Codex are separate products and are not distributed here.
