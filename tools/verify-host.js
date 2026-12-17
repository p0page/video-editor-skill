// Run in functions.exec after loading the installed skill's helpers.
// No import, timeline mutation, memory lookup or export. Optional synthetic MP4 only.
(async function verifyHost({sample, chatcut = false} = {}) {
  const checks = {};
  if (chatcut) {
    const desktop = eval(load('video-editor/desktop'));
    if (typeof desktop !== 'function') throw new Error('Load the installed helpers first.');
    const required = ['list_projects','read_project','inspect_asset','push_asset','edit_item','preview_timeline'];
    const missing = required.filter(name => typeof tools['mcp__chatcut_desktop__'+name] !== 'function');
    checks.missingDesktopTools = missing;
    if (!missing.includes('list_projects')) {
      try {
        const r = await desktop('list_projects', {});
        const isList = value => Array.isArray(value) || Array.isArray(value?.projects);
        checks.desktopRead = !r.isError && (isList(r.structuredContent) || r.content.some(block => {
          if (block.type !== 'text') return false;
          try { return isList(JSON.parse(block.text)); } catch { return false; }
        }));
      } catch { checks.desktopRead = false; }
    }
  }
  checks.nativeTools = ['get_metadata','video_view'].every(name =>
    typeof tools['mcp__codex_apps__video_understanding_'+name] === 'function');
  checks.sample = 'not run';
  if (sample && checks.nativeTools) {
    if (!/^\/.*\/video-editor-check-[\w-]+\/sample\.mp4$/.test(sample))
      throw new Error('Use only the fresh sample path from doctor.py --sample.');
    const watch = eval(load('video-editor/watch'));
    const evidence = await watch({path:sample,start_us:0,end_us:1500000,listen:true,fps:2});
    checks.sample = {frames:evidence.frames_us.length,audioRanges:evidence.heard_us.length};
  }
  return checks;
})
