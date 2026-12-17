# video-editor-skill

A Codex skill for reviewing footage, building rough cuts, and revising editable timelines in **Final Cut Pro** and **ChatCut Desktop** on macOS.

Ask Codex to find a moment in the original footage, assemble a first cut, or check a specific edit. You can take over in your editor and bring Codex back for a targeted revision.

> $video-editor In Final Cut Pro, make a rough cut from the clips in my trip folder. Keep the conversation in sync and put the music on a separate layer. Save a snapshot for our next editing session.

> $video-editor I trimmed the opening by hand. Read the current timeline, leave my opening alone, and check whether the subtitles still line up with the dialogue.

## Choose a workflow

| Workflow | What you can do | What you need |
| --- | --- | --- |
| [Final Cut Pro](skills/video-editor/adapters/fcp.md) | Import a cut, inspect the open timeline, and apply supported edits | A running SpliceKit-enabled copy of Final Cut Pro and the SpliceKit MCP server |
| [ChatCut Desktop](skills/video-editor/adapters/chatcut.md) | Work with project media, transcripts, and editable timelines | [ChatCut Desktop connected to Codex](docs/chatcut-setup.md) through `chatcut_desktop` |
| [Offline FCPXML](skills/video-editor/adapters/fcp.md#readback-and-checks) | Inspect an exported `.fcpxml` or `.fcpxmld` and check placements, audio, and captions | The exported file. No running editor or SpliceKit required |
| [Local footage review](skills/video-editor/references/survey.md) | Generate contact sheets and audio measurements without uploading media | Local originals, FFmpeg, and ffprobe |

Choose one editor for each task. The skill uses original media for timeline placements. Proxies are for review only. Installing the skill leaves your editor installations and global MCP settings untouched.

## Install on macOS

**Ask Codex to install it**

> Install https://github.com/p0page/video-editor-skill for Codex on this Mac. Follow docs/installation.md through verification. Preserve existing installations and settings. Test only with the generated sample, which may be sent to Video Understanding. Do not import media or change projects. Report any steps that still need me.

**Or install from a terminal**

Use macOS 13+, Git, Python 3.9+, FFmpeg, and ffprobe. The Python tools use the standard library. For a new checkout, run these commands from a directory where you can keep the repository.

```sh
git clone https://github.com/p0page/video-editor-skill.git &&
cd video-editor-skill &&
python3 -B tools/install.py &&
python3 -B tools/doctor.py
```

The installer links the skill to this checkout. If you already have a checkout, follow [update or remove](docs/installation.md#update-or-remove). Run the check for your chosen editor from the repository root.

| Check | Command |
| --- | --- |
| Final Cut Pro with the SpliceKit bridge running | `python3 -B tools/doctor.py --backend fcp --live` |
| ChatCut Desktop installation and MCP configuration | `python3 -B tools/doctor.py --backend chatcut` |

Finish [verification in Codex](docs/installation.md#verify-in-codex) in a new conversation. For setup details, see the [installation guide](docs/installation.md) and [troubleshooting](docs/troubleshooting.md).

## Pick up after manual edits

Before a handoff, Codex can save one [comparison snapshot](skills/video-editor/references/checks.md#compare-snapshots) per working timeline. When you return, it can compare that baseline with a fresh read of the same timeline. If you edit in Final Cut Pro without a live connection, export a fresh XML file so Codex can see your changes.

The comparison highlights changes to timing, source ranges, selected audio settings, and Final Cut Pro title or caption text. Repeated clips can make matches ambiguous. Check complex effects, retiming, compound clips, and multicam edits in the editor or a render. The snapshot stores selected timeline details for review. Keep a separate project backup.

[Local checks](skills/video-editor/references/checks.md) run independently. Check [cut points and speech boundaries](skills/video-editor/references/joins.md), compare picture and production audio, or check [subtitle timing](skills/video-editor/references/captions.md) against a transcript. Ask for just the checks you need.

## Review footage and control uploads

The [native reader](skills/video-editor/references/native-audio.md) samples picture and sound and maps proxy timestamps back to the original media. It needs Video Understanding, a model that accepts images and audio, and the Codex JavaScript runtime. Short samples can miss actions between frames.

**Native video registration may upload prepared media even for a short viewing window.** ChatCut import can trigger cloud transcription. For local-only work, use the [offline survey](skills/video-editor/references/survey.md) and skip both services.

```sh
project="sample-edit"
python3 skills/video-editor/scripts/survey.py scan --project "$project" /path/to/clip.mp4
out="$(python3 skills/video-editor/scripts/storage.py path --project "$project")"
python3 skills/video-editor/scripts/overview.py "$out/index.json"
```

[Editing preferences](skills/video-editor/references/taste.md) and source observations stay on your Mac. You can reuse confirmed defaults across editors and keep project-specific choices separate. The [ChatCut adapter](skills/video-editor/adapters/chatcut.md) blocks `manage_memory` calls and filters the memory index from responses. It leaves ChatCut account settings unchanged.

## Manage disk space

Use a stable project ID across sessions. These commands show storage use and preview what cleaning one project would reclaim.

```sh
python3 skills/video-editor/scripts/storage.py status
python3 skills/video-editor/scripts/storage.py clean --project "$project"
```

Append `--apply` to the second command to remove eligible project files and exclusive proxies. Other projects keep their shared proxies. Keep originals, editor dependencies, and deliverables outside the cache.

- **Proxy retention.** All proxies registered to a project get higher priority for 72 hours after the skill last uses it. Expiration of that priority never deletes files. Automatic eviction happens only under pressure from the 20 GiB pool limit or 10 GiB free-space reserve.
- **Project files.** After 30 days of inactivity, subsequent use can clear analysis files, reports, and the comparison snapshot. Preferences and source observations persist separately. No background process monitors edits or project deletion.

Preferences and source observations live under `~/Library/Application Support/video-editor/`. The proxy cache uses `~/Library/Caches/video-editor/` or the existing `~/Library/Caches/chatcut-native-video/` directory. See [project storage](skills/video-editor/references/storage.md) for cleanup scopes and shared proxy behavior.

## Development

Run the tests from the repository root with Python and Node.js. They use generated inputs and mocks.

```sh
python3 -B -m unittest discover -s tests
node --test tests/*.test.js
```

Keep footage, survey output, and private records outside the checkout. Review staged changes and the optional [pre-commit hook](tools/pre-commit) before publishing. Development [measurement history](tools/README.md) is off by default.

[MIT license](LICENSE). Final Cut Pro, SpliceKit, ChatCut, and Codex are separate products and are not distributed here.
