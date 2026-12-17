# Install and verify video-editor

Use this runbook from a trusted checkout on the Mac that will run Codex and the selected editor. The repository contains one editing skill. The installer, diagnostics and development tools stay outside the skill. Keep the checkout in a stable location.

## Prepare the Mac

1. Check `sw_vers -productVersion`, `git --version` and `python3 --version`. Use macOS 13 or newer and Python 3.9 or newer. If developer tools are missing, use `xcode-select --install` and finish Apple's dialog. For a newer Python use the [macOS installer](https://www.python.org/downloads/macos/) or `brew install python` with existing Homebrew. Check again in the shell Codex uses. No Python packages or Node.js are needed for normal editing.
2. Use a local Codex session with file access and the `functions.exec` JavaScript runtime. Full viewing needs Video Understanding and a model that accepts images and audio. Check available tools in the host. If missing, check the host's plugin catalog and workspace policy. Do not assume every account or model offers them. A terminal installation alone cannot grant access.
3. Choose [Final Cut Pro](../skills/video-editor/adapters/fcp.md) or [ChatCut Desktop](chatcut-setup.md) for live editing. Offline inspection needs neither. Use FFmpeg and ffprobe on PATH, in Homebrew or from ChatCut if available. If unavailable or incompatible, install `brew install ffmpeg` with existing Homebrew or use [FFmpeg's download page](https://ffmpeg.org/download.html). You need ffprobe, H.264 encoding, AAC and audio filters. The proxy cache keeps 10 GiB free plus space for a part. The doctor tests the actual binaries selected by the skill.
4. If the repository is absent, run `git clone https://github.com/p0page/video-editor-skill.git` from a persistent directory such as `~/Projects`. For an existing checkout check `git remote get-url origin` and `git status --short`. Preserve local edits. Run the following commands at the repository root.

## Install the link

```sh
python3 -B tools/install.py --dry-run
python3 -B tools/install.py
python3 -B tools/doctor.py --json
```

A fresh install creates `~/.agents/skills/video-editor`. An existing link from `${CODEX_HOME:-$HOME/.codex}/skills/video-editor` to this checkout also works. The installer refuses duplicate locations, other checkouts and regular directories. It never modifies Codex settings. See [Codex skill discovery](https://learn.chatgpt.com/docs/build-skills) and [troubleshooting](troubleshooting.md).

Select only the relevant backend. With no flag the doctor tests shared local tools.
- For FCP run `python3 -B tools/doctor.py --backend fcp`. For live editing start the installed SpliceKit-enabled FCP and add `--live` to verify the bridge. A read-only `status` check via the [FCP adapter](../skills/video-editor/adapters/fcp.md) works even without host MCP registration. Offline XML inspection needs neither SpliceKit nor fcptool.
- For ChatCut run `python3 -B tools/doctor.py --backend chatcut`. Select `--backend both` to check both.

A nonzero doctor exit means a local check failed. Fix the named check and rerun. Exit zero still requires resolving any `manual` entries. CLI configuration is only a hint about the running host. Paths for preferences, observations and proxy caches are created on use. A new user needs no memory migration. Keep local preferences private.

## Verify in Codex

Use a fresh conversation after discovery or MCP changes. Confirm that `$video-editor` resolves to this checkout. If a restart is needed, give the user the handoff below. Keep normal projects untouched. Check for host tool access before sending media.

1. Run the JavaScript block in [Load the Codex helpers](../skills/video-editor/references/host.md) in `functions.exec`. Use `useChatCut = true` only to verify ChatCut. Skip JavaScript checks when using only the FCP CLI.
2. In a second call, load the trusted verification helper from the checkout. When selected it calls the read-only Desktop project list through the adapter, omits project contents from its output and checks native tool availability. No media is submitted by this call.

```javascript
const installed = load("video-editor/dir");
const quoted = "'" + installed.replaceAll("'", "'\\''") + "'";
const probe = await tools.exec_command({cmd:"cd -P " + quoted + " && cat ../../tools/verify-host.js"});
if (probe.exit_code !== 0) throw new Error("Use the actual checkout directory.");
store("video-editor/verify-host", probe.output);
text(await eval(probe.output)({chatcut:load('video-editor/useChatCut')}));
```

For Desktop expect `missingDesktopTools: []` and `desktopRead: true`. For native viewing expect `nativeTools: true`. The sample should say `not run` so far. Follow [connection recovery](troubleshooting.md) on failure. Discovery of write tools does not validate a write.

3. For an authorized synthetic media test, run `python3 -B tools/doctor.py --sample --json` at the repository root. Extract the absolute path from the successful `Proxy` row's `detail`. Use only this newly generated file. Registration can upload it. Skip this step for local-only requests and mark native viewing unverified. Do not substitute a project clip.
4. In `functions.exec`, replace the placeholder with that exact path and run the following.

```javascript
const sample = "ABSOLUTE_PATH_FROM_DOCTOR";
text(await eval(load("video-editor/verify-host"))({sample}));
```

Confirm nonzero `frames` and `audioRanges` **and** inspect the actual response. Expect three blue frames and a steady tone lasting about 1.5 seconds. A model that cannot hear it must report audio perception as unverified. Remove only the generated sample and its empty temporary folder after the test. A repeat in the same session may reuse an audio interval. Never reset the session budget to force it.

5. Report link discovery, proxy/audio/cache, selected editor read and required tool availability, native picture and sound separately. Name failed or unverified steps and the specific recovery. The standard check does not create, edit or export a project. A write test needs a separate request and a disposable project.

If a new conversation is necessary, give the user this prompt with the real path substituted.

> Use $video-editor. Continue installation from CHECKOUT/docs/installation.md at “Verify in Codex”. Check the selected editor read-only. Use only the generated sample if authorized. Report missing capabilities. Do not change projects.

## Update or remove

From the same checkout run `git status --short`. If clean, run `git pull --ff-only`, repeat `python3 -B tools/install.py`, then repeat local and live verification. A symlink exposes local edits immediately. Reload helpers after changes. Never reset a dirty checkout during installation.

Preview removal with `python3 -B tools/install.py --uninstall --dry-run`, then use `python3 -B tools/install.py --uninstall` before moving or deleting this checkout. This removes only a link owned by this checkout. It leaves projects, personal data, the checkout, Desktop, MCP and any optional client rules intact. Undo only configuration edits you made by comparing with your backup.
