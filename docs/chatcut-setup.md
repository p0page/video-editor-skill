# Connect ChatCut Desktop to Codex

The required server name is `chatcut_desktop`. The adapter calls tools under that exact namespace. Use the local Desktop server for editable local timelines. A hosted web connector or a working standalone CLI does not establish this connection in Codex.

## Required setup

1. Check for the running host's `chatcut_desktop` tools first. If present, proceed directly to [live verification](installation.md#verify-in-codex). With the Codex CLI, `codex mcp list` can help identify the registered name. Do not paste server URLs with credentials, environment secrets or full configuration into chat.
2. If Desktop is installed, open it with `open -a ChatCut`. Check its agent integration for Codex and reconnect the client. If supplied, follow the installed `~/.agents/skills/chatcut-doctor/SKILL.md` for your version. For versions with the guarded ChatCut CLI and npm available, the reconnect command is `npx --yes --prefer-online @chatcut/cli@latest connect --no-install --json`. If unsupported, follow the official instructions. Keep the no-install guard when reconnecting.
3. If Desktop is absent, use the [official ChatCut agent installer](https://chatcut.io/docs/agent-plugin) on this Mac. Review the current vendor instructions and install scope first. Desktop may register MCP servers and bundled guides in multiple detected clients. Respect the user's installation authorization and host approval flow. The official macOS script can be downloaded for review before execution.

```sh
setup_dir="$(mktemp -d)" && curl -fsSL https://chatcut.io/install.sh -o "$setup_dir/chatcut-install.sh"
```

Inspect the downloaded file. Once authorized, run `sh "$setup_dir/chatcut-install.sh"` in the same shell after a successful download. Alternatively use ChatCut's signed Desktop installer. Complete any required sign-in inside the app. Never request credentials in chat.

4. Reload Codex and start a new conversation. Confirm the server and tool names via [live verification](installation.md#verify-in-codex). If registration is still missing and Desktop explicitly supplies a streamable HTTP endpoint, use `codex mcp add chatcut_desktop --url "$CHATCUT_MCP_URL"` with that exact local value, only if the name is unused. For other transports use the vendor's registration. Preserve authentication and existing client integrations. Do not guess ports, overwrite an existing entry or copy another machine's gateway. See [Codex MCP configuration](https://learn.chatgpt.com/docs/extend/mcp).

## Optional Codex-wide isolation

The editing adapter already rejects account memory calls and filters the separate memory index. No global policy changes are required for that behavior. The following settings affect **all** Codex workflows in this profile. Apply only when requested. Before changing `${CODEX_HOME:-$HOME/.codex}/config.toml`, make a private backup outside the checkout and preserve all unrelated settings.

- For client-wide account memory isolation, merge `"manage_memory"` into the existing `disabled_tools` list under `[mcp_servers.chatcut_desktop]`. If missing, add `disabled_tools = ["manage_memory"]` in that table. Avoid duplicate keys and tables. Leave other restrictions intact. A deny list permits new tools by default. Do not add an allow list or copy a personal publishing policy.
- To show only this editing entry alongside unrelated skills, run `python3 -B tools/install.py --guide-config` from the checkout. This prints proposed `[[skills.config]]` blocks for installed Desktop-managed guides. Review the paths and merge missing entries only. Check existing name and path rules before changing them. The last matching rule wins. Keep the guides on disk for specialist lookups. If the Desktop manifest is absent, inspect the installed guides and use [individual skill settings](https://learn.chatgpt.com/docs/build-skills) instead of wildcard disabling.
- Restart or reconnect Codex and verify in a new conversation. Check the tool and skill lists without calling account memory. The guides should remain readable on disk. Recheck after Desktop updates, as new guides may appear. To revert, remove only the additions from this procedure.
