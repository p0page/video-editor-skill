# video-editor-skill

A Codex skill for reviewing local video and building editable rough cuts in ChatCut Desktop. It can also pick up an existing timeline after manual edits.

One model reviews sparse native video windows across the originals, looks closer where action or dialogue matters, and makes the cut in context. Source notes, proxy preparation and risk checks run locally. ChatCut handles the project, original media, existing transcripts, timeline operations and rendered previews.

## Install on macOS

Use Python 3.9 or newer and FFmpeg with ffprobe. The scripts can also use the helpers bundled with ChatCut Desktop. Timeline editing requires a working ChatCut Desktop MCP connection in Codex. Native video review requires Video Understanding and a model that can receive the requested media.

From a terminal, clone the repository and link just the skill directory. The guard leaves any existing install untouched.

```sh
git clone https://github.com/p0page/video-editor-skill.git
cd video-editor-skill
skills="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills"
if [ ! -e "$skills/video-editor" ] && [ ! -L "$skills/video-editor" ]; then
  ln -s "$PWD/skills/video-editor" "$skills/video-editor"
else
  echo "An installation already exists. Check it before replacing it."
fi
```

Open a new Codex conversation and invoke `$video-editor`. For example, ask it to review selected clips and suggest a sequence before changing the timeline. For subsequent edits, point it at the same project. A symlink exposes your local changes immediately, including uncommitted edits.

## Native viewing and private defaults

The [native reader](skills/video-editor/references/native-audio.md) maps fixed proxy parts back to original time. It samples frames and short sound windows. A sparse pass does not guarantee continuous viewing. `records.py` reuses prior observations without requiring a scan. The editor always receives the originals.

[Editorial defaults](skills/video-editor/references/taste.md) are private to the local account. Confirmed project and genre rules guide the edit. At delivery or a requested export the skill checks for useful feedback. Inferences stay inactive until confirmed. There is no watcher or comparison of manual edits.

The [Desktop adapter](skills/video-editor/adapters/chatcut.md) rejects `manage_memory` calls and drops the separate `<memory>` index ChatCut may append to ordinary responses. For a client-wide block, append `"manage_memory"` to `disabled_tools` under the existing `[mcp_servers.chatcut_desktop]` in your Codex configuration. Preserve other entries and reconnect the client. This affects every Codex workflow using that server. It leaves ChatCut's own account settings unchanged. The adapter filters returned data, so the server may still generate an index internally.

## Optional offline inspection

No timeline or external recognition service is required for the following commands. Use a separate working folder for each project. Pass the current input list when refreshing the index.

```sh
out="$(mktemp -d)"
python3 skills/video-editor/scripts/survey.py scan --out "$out" /path/to/clip.mp4
python3 skills/video-editor/scripts/overview.py "$out/index.json"
```

The [survey guide](skills/video-editor/references/survey.md) describes how to review sheets, record observations and resume. Source times are microseconds. A sample can miss a short action, so review the original frames for precise edits.

## Cut review

[Join review](skills/video-editor/references/joins.md) compares retained shots with omitted footage, checks whether an action and its response survive the cut, and flags word boundaries, fades and abrupt level changes. The model identifies which moments belong together. The local checker uses source ranges, transcript timestamps and cached 20 ms audio levels. It suggests native windows for uncertain joins without a survey dependency. It checks proposed edits and complete ChatCut timeline snapshots, including unlinked sound and mix changes. A draft explanation is separate from sampled review of a rendered cut. A structural pass cannot establish editorial quality.

Join audits automatically keep a [local history of measurements](tools/README.md) for up to 90 days, 2,000 entries or 64 MiB of payloads. Set `VIDEO_EDITOR_AUDIT_HISTORY=0` to disable it. This history is separate from project reports and preferences. It adds no model requests, background jobs or output to the edit. Development analysis requires an explicit request.

## Privacy and development

- Keep footage, survey output, personal preferences and project records outside this checkout. Survey files contain images and local paths. Observations live under `~/Library/Application Support/video-editor/` and proxies under `~/Library/Caches/chatcut-native-video/`.
- Native video registration may upload the prepared media, even if the requested viewing window is short. ChatCut import can trigger cloud transcription. For local-only analysis use the local survey commands and avoid these services.
- Review `git diff --cached` before publishing. The ignore rules do not protect personal text added to a tracked source file. To enable the staged-file check in another clone, run `git config --local core.hooksPath tools` after reviewing [the hook](tools/pre-commit).
- Run `python3 -B -m unittest discover -s tests` and `node --test tests/*.test.js` from the repository root. Tests use generated input or mocks and do not touch a real project.

[MIT license](LICENSE). ChatCut and Codex are separate products and are not distributed here.
