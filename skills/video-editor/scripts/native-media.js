// functions.exec entry. Source time in integer microseconds. Raw media never goes into store().
(async function watch({path,start_us,end_us,listen=false,review=false,fps=2,resolution=216}) {
  if (typeof path !== "string" || !path.startsWith("/") || !Number.isSafeInteger(start_us) ||
      !Number.isSafeInteger(end_us) || start_us<0 || end_us<=start_us || !Number.isFinite(fps) ||
      fps<=0 || (end_us-start_us)*fps>24000000 || (listen && end_us-start_us>8000000))
    throw new Error("Choose an absolute source and a window of up to 24 frames and 8 seconds of audio.");
  const quote = s => "'" + s.replaceAll("'", "'\\''") + "'";
  const script = load("video-editor/dir") + "/scripts/media.py";
  const cmd = "python3 " + quote(script) + " prepare " + quote(path) +
              " --start-us " + start_us + " --end-us " + end_us;
  async function prep(force) {
    let r = await tools.exec_command({cmd:cmd + (force ? " --proxy" : ""), yield_time_ms:30000});
    let out = r.output;
    while (r.session_id) {
      r = await tools.write_stdin({session_id:r.session_id, chars:"", yield_time_ms:30000});
      out += r.output;
    }
    if (r.exit_code !== 0) throw new Error(out.slice(-500));
    const parsed = JSON.parse(out);
    return parsed.parts ?? [parsed];
  }
  const audioReader = eval(load("video-editor/native-audio-reader"));
  if (listen && typeof audioReader !== "function") throw new Error("Load the audio reader.");
  // Return timestamp labels only. The caller decides which samples were seen.
  const evidence = {frames_us:[], heard_us:[]};
  async function view(parts) {
    for (const p of parts) {
      const key = "video-editor/ref/" + p.media_id;
      let meta = load(key);
      if (!meta?.source_ref) {
        const res = await tools.mcp__codex_apps__video_understanding_get_metadata({path:p.path});
        meta = res.structuredContent;
        if (!meta?.source_ref) {
          if (p.delivery==="original") return view(await prep(true));
          throw new Error(res.content[0]?.text || "Video registration failed.");
        }
        store(key,meta);
      }
      const start = p.read_start_us/1e6;
      const end = Math.min(p.read_end_us/1e6,meta.duration_seconds);
      if (!(end>start)) throw new Error("Window outside prepared media.");
      const hear = listen && meta.has_audio;
      const bound = t => Math.min(p.input_duration_us, p.input_origin_us + Math.round(t * 1e6));
      function label(s) {
        const frame = /^Frame at ([0-9.]+) seconds/.exec(s);
        if (frame) {
          const t = bound(Number(frame[1]));
          if (t >= start_us && t < end_us) evidence.frames_us.push(t);
        }
        const sound = /^Audio samples \[(\d+),\s*(\d+)\) at (\d+) Hz/.exec(s);
        if (hear && sound && Number(sound[3]) > 0) {
          const a = Math.max(start_us, bound(sound[1]/sound[3]));
          const b = Math.min(end_us, bound(sound[2]/sound[3]));
          if (a < b) evidence.heard_us.push([a,b]);
        }
      }
      const args = {source_ref:meta.source_ref,start,end,fps,resolution,
                    modalities:hear?["frames","audio"]:["frames"]};
      text({input_origin_us:p.input_origin_us,requested_file_seconds:[start,end],has_audio:meta.has_audio});
      try {
        if (hear) {
          const sent = await audioReader(args,review?"review":"select",label);
          if (sent === false) store(key,null);
        } else {
          const r = await tools.mcp__codex_apps__video_understanding_video_view(args);
          if (r.isError) throw new Error(r.content[0]?.text || "Frame read failed");
          for (const b of r.content) {
            if (b.type==="text") { text(b.text); label(b.text); }
            if (b.type==="image") image(b);
          }
        }
      } catch (e) {
        store(key,null);
        throw e;
      }
    }
  }
  await view(await prep(false));
  return evidence;
})
