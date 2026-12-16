const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function adapter(tools) {
  const script = file => readFileSync(path.join(__dirname, '../skills/video-editor/adapters', file), 'utf8');
  const wrapper = script('desktop.js');
  const ctx = vm.createContext({tools, load: key => key === 'video-editor/desktop' ? wrapper : undefined});
  return {desktop: vm.runInContext(wrapper, ctx), transcript: vm.runInContext(script('chatcut.js'), ctx)};
}

test('block every account memory action before dispatch, including the default list', async () => {
  let calls = 0;
  const {desktop} = adapter({mcp__chatcut_desktop__manage_memory(){calls++;}});
  for (const action of [undefined,'list','read','write','delete'])
    await assert.rejects(desktop('manage_memory',{action}),/local editorial defaults/);
  assert.equal(calls,0);
});

test('filter the separate index and keep new tools, project text, media and errors intact', async () => {
  const blocks = [{type:'text',text:'{"caption":"<memory>literal</memory>"}'},
    {type:'image',data:'mock'}, {type:'text',text:'<assets>example</assets>'}];
  const index = {type:'text',text:' \n<memory>mock private defaults</memory>'};
  const {desktop} = adapter({async mcp__chatcut_desktop__future_editor_tool(args) {
    assert.equal(args.projectId,'example');
    return {content:[...blocks,index],isError:true,structuredContent:{code:7}};
  }});
  const r = await desktop('future_editor_tool',{projectId:'example'});
  assert.deepEqual(r.content,blocks);
  assert.equal(r.isError,true);
  assert.equal(r.structuredContent.code,7);
});

test('transcript requests use the same filter before reading project JSON', async () => {
  const {transcript} = adapter({async mcp__chatcut_desktop__inspect_asset() {
    return {content:[{type:'text',text:'<memory>ignored</memory>'},
      {type:'text',text:JSON.stringify({asset:{contentSha256:'x',transcript:{state:'ready'}},
       transcript:[{startUs:0,endUs:500000,text:'line',segmentIndex:1,wordIndex:1}]})}]};
  }});
  const r=await transcript({projectId:'p',assetId:'a',end_us:1000000});
  assert.equal(r.rows[0].text,'line');
});

test('sentence-only ChatCut results retain coarse precision', async () => {
  const {transcript}=adapter({async mcp__chatcut_desktop__inspect_asset() {
    return {content:[{type:'text',text:JSON.stringify({asset:{transcript:{state:'ready'}},
      transcript:[{segmentIndex:1,startUs:0,endUs:900000,text:'one line'},
                  {segmentIndex:2,wordIndex:0,startUs:900000,endUs:1000000,text:'two'}]})}]};
  }});
  const {rows}=await transcript({projectId:'p',assetId:'a',end_us:1000000});
  assert.equal(rows[0].precision,'segment');
  assert.equal(rows[1].precision,'word');
});
