// functions.exec entry. Source time in integer microseconds. Raw media never goes into store().
(async function watch({path,start_us,end_us,listen=false,review=false,fps=2,resolution=216,audio_index,preview,project}) {
  const audioReader = eval(load("video-editor/native-audio-reader"));
  if (!audioReader?.limits) throw new Error("Reload the viewing helpers.");
  const limits = audioReader.limits;
  if (preview && (!review || !preview.timeline_id || !Number.isSafeInteger(preview.from_frame) ||
      preview.from_frame < 0 || !Array.isArray(preview.ids) || !preview.ids.length))
    throw new Error("Bind this review to a timeline, render start and pending IDs.");
  if (audio_index != null && (!Number.isSafeInteger(audio_index) || audio_index<0))
    throw new Error("Invalid audio stream index");
  if (typeof path !== "string" || !path.startsWith("/") || !Number.isSafeInteger(start_us) ||
      !Number.isSafeInteger(end_us) || start_us<0 || end_us<=start_us || !Number.isFinite(fps) ||
      fps<=0 || (end_us-start_us)*fps>limits.frames*1e6 || (listen && end_us-start_us>limits.windowSeconds*1e6))
    throw new Error("Choose an absolute source and a window within the configured frame and audio budgets.");
  if (project != null && (typeof project !== 'string' || !project.trim() || project.includes('\0')))
    throw new Error("Expected a project ID");
  const quote = s => "'" + s.replaceAll("'", "'\\''") + "'";
  const script = load("video-editor/dir") + "/scripts/media.py";
  const cmd = "python3 " + quote(script) + " prepare " + quote(path) +
              " --start-us " + start_us + " --end-us " + end_us + " --max-mib " + limits.maxMiB +
              (audio_index == null ? "" : " --audio-index " + audio_index) +
              (project == null ? "" : " --project=" + quote(project));
  async function prep(force) {
    let r = await tools.exec_command({cmd:cmd + (force ? " --proxy" : ""), yield_time_ms:30000});
    let out = r.output;
    while (r.session_id) {
      r = await tools.write_stdin({session_id:r.session_id, chars:"", yield_time_ms:30000});
      out += r.output;
    }
    if (r.exit_code !== 0) throw new Error(out.slice(-500));
    const parsed = JSON.parse(out);
    if (parsed.review_color) evidence.review_color = parsed.review_color;
    return parsed.parts ?? [parsed];
  }

  // Pair labels with delivered media. The caller still verifies visible output.
  const evidence = {frames_us:[], heard_us:[]};
  if (preview) evidence.preview = {timeline_id:preview.timeline_id, ids:preview.ids,
    from_frame:preview.from_frame, media_ids:[]};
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
      if (preview) evidence.preview.media_ids.push(p.media_id);
      const start = p.read_start_us/1e6;
      const end = Math.min(p.read_end_us/1e6,meta.duration_seconds);
      if (!(end>start)) throw new Error("Window outside prepared media.");
      const hear = listen && meta.has_audio;
      const bound = t => Math.min(p.input_duration_us, p.input_origin_us + Math.round(t * 1e6));
      function labels(blocks) {
        let nextFrame, nextAudio;
        for (const b of blocks) {
          if (b.type==="text") {
            if (/^Frame at /.test(b.text)) nextFrame=b.text;
            if (/^Audio (?:samples )?\[/.test(b.text)) nextAudio=b.text;
          }
          if (b.type==="image" && b.data && nextFrame) { label(nextFrame); nextFrame=null; }
          if (b.type==="audio" && b.data && nextAudio) { label(nextAudio); nextAudio=null; }
        }
      }
      function label(s) {
        const frame = /^Frame at ([0-9.]+) seconds/.exec(s);
        if (frame) {
          const t = bound(Number(frame[1]));
          if (t >= start_us && t < end_us) evidence.frames_us.push(t);
        }
        const sound = /^Audio samples \[(\d+),\s*(\d+)\) at (\d+) Hz/.exec(s);
        const seconds = /^Audio \[(\d+(?:\.\d+)?)s,\s*(\d+(?:\.\d+)?)s[\])]/.exec(s);
        const pair = seconds || sound;
        const scale = seconds ? 1 : Number(sound?.[3]);
        if (hear && pair && scale > 0) {
          const a = Math.max(start_us, bound(start), bound(pair[1]/scale));
          const b = Math.min(end_us, bound(end), bound(pair[2]/scale));
          if (a < b) {
            if (evidence.heard_us.length && evidence.audio_index !== p.audio_index)
              throw new Error("Audio stream changed during viewing.");
            evidence.audio_index = p.audio_index;
            evidence.heard_us.push([a,b]);
          }
        }
      }
      const args = {source_ref:meta.source_ref,start,end,fps,resolution,
                    modalities:hear?["frames","audio"]:["frames"]};
      text({input_origin_us:p.input_origin_us,audio_index:p.audio_index,requested_file_seconds:[start,end],has_audio:meta.has_audio});
      try {
        const sent = hear && await audioReader(args, review?"review":"select", labels);
        if (!sent) {
          args.modalities = ["frames"];
          const r = await tools.mcp__codex_apps__video_understanding_video_view(args);
          if (r.isError) throw new Error(r.content[0]?.text || "Frame read failed");
          labels(r.content);
          for (const b of r.content) {
            if (b.type==="text") { text(b.text); }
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
