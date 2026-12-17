const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const os = require('node:os');
const cp = require('node:child_process');
const root = path.resolve(__dirname,'..');
const snippet = name => fs.readFileSync(path.join(root,name),'utf8').split('```javascript\n')[1].split('```')[0];

test('documented bootstrap works with quoted paths and both installation locations', async t => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(),"skill ' $ test-"));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const profile = path.join(home,'profile');
  const stored = new Map();
  const outputs = [];
  const invoked = [];
  const ctx = vm.createContext({store:(k,v)=>stored.set(k,v),load:k=>stored.get(k),text:x=>outputs.push(x),
    tools:{async exec_command({cmd}){
      const result = cp.spawnSync('/bin/sh',['-c',cmd],{env:{...process.env,HOME:home,CODEX_HOME:profile},encoding:'utf8'});
      return {exit_code:result.status,output:result.stdout};
    }}});
  for (const name of ['list_projects','read_project','edit_item','inspect_asset','preview_timeline','push_asset']){
    ctx.tools['mcp__chatcut_desktop__'+name]=async()=>{
      invoked.push(name);
      return {content:[{type:'text',text:'{"projects":[]}'},{type:'text',text:'<memory>private</memory>'}]};
    };
  }
  const run = (name, chatcut=true) => vm.runInContext('(async()=>{'+
    (chatcut ? snippet(name).replace('useChatCut = false','useChatCut = true') : snippet(name))+'})()',ctx);
  for (const base of [path.join(home,'.agents'),profile]) {
    const link = path.join(base,'skills/video-editor');
    fs.mkdirSync(path.dirname(link),{recursive:true});
    fs.symlinkSync(path.join(root,'skills/video-editor'),link);
    stored.clear();
    await run('skills/video-editor/references/host.md',false);
    assert.equal(stored.has('video-editor/desktop'),false);
    await run('skills/video-editor/references/host.md');
    assert.equal(stored.get('video-editor/dir'),path.join(fs.realpathSync(path.dirname(link)),'video-editor'));
    await run('docs/installation.md');
    assert.equal(outputs.at(-1).desktopRead,true);
    assert.equal(outputs.at(-1).nativeTools,false);
    assert.equal(outputs.at(-1).sample,'not run');
    fs.unlinkSync(link);
  }
  assert.deepEqual(invoked,['list_projects','list_projects']);
  assert.ok(!JSON.stringify(outputs).includes('private'));
  ctx.tools.mcp__chatcut_desktop__list_projects=async()=>({content:[{type:'text',text:'sign in'}]});
  const noAccess = await vm.runInContext(stored.get('video-editor/verify-host'),ctx)({chatcut:true});
  assert.equal(noAccess.desktopRead,false);
});
