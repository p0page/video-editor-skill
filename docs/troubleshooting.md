# Troubleshooting installation

Run `python3 -B tools/doctor.py` from the checkout after a repair. A pass on disk still needs [verification in the current host](installation.md#verify-in-codex).

| Symptom | Action |
|---|---|
| Existing directory, different link or two locations | Inspect both `~/.agents/skills/video-editor` and `${CODEX_HOME:-$HOME/.codex}/skills/video-editor` with `ls -ld` and `readlink`. Reuse the original checkout or ask which installation to retain. Preserve uncommitted work. |
| Broken symlink | Check that its old target is genuinely gone, including disconnected volumes. From the intended checkout run `python3 -B tools/install.py --repair --dry-run`, then repeat without `--dry-run` for an approved replacement. |
| Skill absent in Codex | Confirm the linked SKILL.md is readable by the app's user, the same profile is active and no matching skill rule disables it. Reload Codex and start a new chat. |
| FFmpeg or proxy error | Check free space, permissions and both binaries. The resolver checks PATH, Homebrew locations and finally bundled ChatCut helpers. |
| FCP bridge unavailable | Run `tools/doctor.py --backend fcp --live` with Python. Check the SpliceKit server path and running FCP instance. Use a fresh exported XML for offline work when available. |
| ChatCut MCP configuration exists but tools are missing | Follow [ChatCut setup](chatcut-setup.md). Check the active profile, `enabled`, tool restrictions, workspace policy and the exact server name. Reconnect before reinstalling. A CLI-only connection is incomplete. |
| Project listing fails | Open Desktop, follow any local sign-in or permission instructions and retry only the read. An empty project list is valid. Do not test with a project edit. |
| Video Understanding or JS runtime missing | Check the active host, plugin access and model capabilities. Use [offline inspection](../skills/video-editor/references/survey.md) for local work only when appropriate. Report native review as unavailable. |
| Audio ranges empty | Check for an actual audio block, usable timing labels, a model with audio input and remaining session budget. Reuse verified receipts. Never count a transcript as listening. |
| Unexpected account memory or guide prompts | Confirm the adapter was loaded first. Inspect [optional isolation](chatcut-setup.md#optional-codex-wide-isolation) without reading or syncing account memory. |
