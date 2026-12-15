const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

test('release failures, deduplicate, and reserve timeline listening time', async () => {
  let state, calls = 0, fail = true;
  const read = vm.runInNewContext(fs.readFileSync(path.join(__dirname,
    '../skills/video-editor/scripts/native-audio.js'), 'utf8'), {
    load: () => structuredClone(state),
    store: (_, value) => { state = structuredClone(value); },
    text() {}, audio() {},
    tools: { async mcp__codex_apps__video_understanding_video_view() {
      calls++;
      return fail ? {isError:true,content:[]} : {content:[{type:'audio',data:'mock'}]};
    }}
  });
  const a = {source_ref:'fixture',start:0,end:8,modalities:['audio']};
  await assert.rejects(read({...a,end:115}));
  await read(a);
  assert.equal(state.milliseconds,0);
  fail = false;
  await read(a);
  await read({...a,start:1,end:5});
  assert.equal(calls,2);
  await Promise.all(Array.from({length:10},(_,i)=>read({...a,source_ref:'s'+i})));
  assert.equal(state.milliseconds,24000);
  for (let i=0;i<11;i++) await read({...a,source_ref:'r'+i,end:4},'review');
  assert.equal(state.milliseconds,60000);
});
