// Load once in functions.exec. Pass phase "review" for placed joins or the final mix.
(async function readNativeAudio(args, phase = "select", onLabel = () => {}) {
  const key = "video-editor/native-audio-budget-v1";
  const state = () => load(key) ?? {milliseconds: 0, windows: []};
  const {source_ref: ref, start, end, modalities} = args ?? {};
  if (typeof ref !== "string" || !ref || !Array.isArray(modalities) ||
      !modalities.includes("audio") || !["select","review"].includes(phase))
    throw new Error("Provide source_ref, audio and a known phase.");
  if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 ||
      end <= start || end - start > 8.0000001 || args.cursor)
    throw new Error("Use a single explicit audio window up to 8 seconds without pagination.");
  const ms = Math.round((end - start) * 1e6) / 1000;
  const id = JSON.stringify([ref, start, end]);
  const budget = state();
  if (budget.windows.some(entry => {
    const [source, left, right] = JSON.parse(entry);
    return ref === source && start >= left && end <= right;
  })) {
    text("Audio already requested for this interval. Consult the observation log.");
    return;
  }
  if (budget.milliseconds + ms > (phase === "review" ? 60000 : 24000)) {
    text("Insufficient audio budget for this window. Used " + budget.milliseconds +
         " ms of 60000, with the last 36000 reserved for timeline review.");
    return;
  }
  // Reserve before the first await. On failure release only this request.
  budget.milliseconds += ms;
  budget.windows.push(id);
  store(key, budget);
  let sent = false;
  try {
    const result = await tools.mcp__codex_apps__video_understanding_video_view(args);
    if (result.isError || !result.content.some(b => b.type === "audio" && b.data)) {
      text(result.content.find(b => b.type === "text")?.text || "Audio unavailable.");
      return false;
    }
    for (const b of result.content) {
      if (b.type === "text") { text(b.text); onLabel(b.text); }
      if (b.type === "image") image(b);
      if (b.type === "audio" && b.data) { audio(b); sent = true; }
    }
  } finally {
    if (!sent) {
      const now = state();
      now.milliseconds = Math.max(0, now.milliseconds - ms);
      now.windows = now.windows.filter(w => w !== id);
      store(key, now);
    }
  }
})
