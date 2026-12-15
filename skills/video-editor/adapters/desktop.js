// functions.exec entry for ChatCut Desktop. Keep the normal MCP result shape.
(async function desktop(name, args = {}) {
  if (typeof name !== "string" || !/^[a-zA-Z0-9_-]+$/.test(name) || name === "manage_memory")
    throw new Error("Use the local editorial defaults for preferences.");
  const invoke = tools["mcp__chatcut_desktop__" + name];
  if (typeof invoke !== "function") throw new Error("Unavailable ChatCut tool: " + name);
  const result = await invoke(args);
  // Desktop appends its account index as a separate text block on first use.
  // Never rewrite project JSON, transcript text, media or unrelated attachments.
  const content = result.content.filter(block =>
    !(block.type === "text" && /^\s*<memory(?:\s|>)/i.test(block.text)));
  return {...result, content};
})
