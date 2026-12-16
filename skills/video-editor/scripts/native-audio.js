// Load once in functions.exec. Pass phase "review" for placed joins or the final mix.
(() => {
const defaults = {frames:24, windowSeconds:8, selectMs:24000, totalMs:60000, maxMiB:24};
const limits = {...defaults, ...load("video-editor/limits")};
if (Object.keys(limits).some(k => !Object.hasOwn(defaults,k)) ||
    Object.values(limits).some(v => !Number.isSafeInteger(v) || v < 1) ||
    limits.selectMs > limits.totalMs) throw new Error("Invalid viewing limits.");
async function readNativeAudio(args, phase = "select", onBlocks = () => {}) {
  const key = "video-editor/native-audio-budget-v1";
  const state = () => load(key) ?? {milliseconds: 0, windows: []};
  const {source_ref: ref, start, end, modalities} = args ?? {};
  if (typeof ref !== "string" || !ref || !Array.isArray(modalities) ||
      !modalities.includes("audio") || !["select","review"].includes(phase))
    throw new Error("Provide source_ref, audio and a known phase.");
  if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 ||
      end <= start || end - start > limits.windowSeconds + 1e-7 || args.cursor)
    throw new Error("Use a single explicit audio window within the host budget without pagination.");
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
  if (budget.milliseconds + ms > (phase === "review" ? limits.totalMs : limits.selectMs)) {
    text("Insufficient audio budget for this window. Used " + budget.milliseconds +
         " ms of " + limits.totalMs + " ms.");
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
      if (b.type === "text") text(b.text);
      if (b.type === "image") image(b);
      if (b.type === "audio" && b.data) { audio(b); sent = true; }
    }
    onBlocks(result.content);
    return true;
  } finally {
    if (!sent) {
      const now = state();
      now.milliseconds = Math.max(0, now.milliseconds - ms);
      now.windows = now.windows.filter(w => w !== id);
      store(key, now);
    }
  }
}
return Object.assign(readNativeAudio,{limits});
})()
