const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

test('release failures, deduplicate, and reserve timeline listening time', async () => {
  let state, calls = 0, fail = true;
  const read = vm.runInNewContext(fs.readFileSync(path.join(__dirname,
    '../skills/video-editor/scripts/native-audio.js'), 'utf8'), {
    load: k => k.endsWith("/limits") ? undefined : structuredClone(state),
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

test('native evidence maps returned samples across a proxy seam and never invents heard intervals', async () => {
  const stored = new Map([['video-editor/dir','/skill']]);
  const load = k => stored.get(k);
  const store = (k,v) => stored.set(k,v);
  const parts = [0,120000000].map((origin,i)=>({
    input_origin_us:origin, input_duration_us:180000000, audio_index:2,
    read_start_us:i?0:119000000,read_end_us:i?1000000:120000000,
    media_id:String(i),path:'/part'+i
  }));
  let played = 0;
  const ctx = {load,store,text(){},image(){},audio(){played++}, tools:{
    async exec_command({cmd}){
      assert.ok(cmd.includes(" --project='my film'"));
      return {exit_code:0,output:JSON.stringify({parts})};
    },
    async mcp__codex_apps__video_understanding_get_metadata({path}){
      return {structuredContent:{source_ref:path,duration_seconds:120,has_audio:true}};
    },
    async mcp__codex_apps__video_understanding_video_view({start,end,modalities}){
      const content=[{type:'text',text:'Frame at '+start+'.250 seconds.'},{type:'image',data:'mock'}];
      if(modalities.includes('audio')) content.push(
        {type:'text',text:'Audio samples ['+(start*24000)+', '+(end*24000)+') at 24000 Hz.'},
        {type:'audio',data:'mock'});
      return {content};
    }
  }};
  const script = name => fs.readFileSync(path.join(__dirname,'../skills/video-editor/scripts/'+name+'.js'),'utf8');
  store('video-editor/native-audio-reader',script('native-audio'));
  const watch=vm.runInNewContext(script('native-media'),ctx);
  const args={project:'my film',path:'/source',start_us:119000000,end_us:121000000};
  const seen = await watch(args);
  assert.deepEqual(Array.from(seen.frames_us),[119250000,120250000]);
  assert.equal(seen.heard_us.length,0);
  const heard = await watch({...args,listen:true});
  assert.equal(heard.audio_index,2);
  assert.deepEqual(structuredClone(heard.heard_us),[[119000000,120000000],[120000000,121000000]]);
  assert.equal((await watch({...args,listen:true})).heard_us.length,0);
  assert.equal(played,2);
});

test('audio limits never suppress a denser view, and receipts require delivered content', async () => {
  const stored = new Map([['video-editor/dir','/skill'],
    ['video-editor/limits',{frames:30,selectMs:4000,totalMs:8000}]]);
  const get = file => fs.readFileSync(path.join(__dirname,'../skills/video-editor/scripts/'+file+'.js'),'utf8');
  stored.set('video-editor/native-audio-reader',get('native-audio'));
  const calls = [];
  const ctx = {load:k=>stored.get(k),store:(k,v)=>stored.set(k,v),text(){},image(){},audio(){},tools:{
    async exec_command({cmd}) {
      const start = Number(/--start-us (\d+)/.exec(cmd)[1]);
      return {exit_code:0,output:JSON.stringify({media_id:'m',path:'/clip',input_origin_us:0,
        input_duration_us:8000000,read_start_us:start,read_end_us:start+4000000})};
    },
    async mcp__codex_apps__video_understanding_get_metadata(){
      return {structuredContent:{source_ref:'video',duration_seconds:8,has_audio:true}};
    },
    async mcp__codex_apps__video_understanding_video_view({start,fps,modalities}){
      calls.push([fps,modalities.join(',')]);
      const content=[{type:'text',text:'Frame at '+start+'.100 seconds.'},{type:'image',data:'mock'},
        {type:'text',text:'Frame at '+start+'.500 seconds.'}];
      if(modalities.includes('audio')) content.push(
        {type:'text',text:'Audio samples ['+(start*24000)+', '+((start+4)*24000)+') at 24000 Hz.'},
        {type:'audio',data:'mock'});
      return {content};
    }
  }};
  const watch = vm.runInNewContext(get('native-media'),ctx);
  const args={path:'/clip',start_us:0,end_us:4000000,listen:true,fps:1};
  await watch(args);
  const detail = await watch({...args,fps:7});
  assert.deepEqual(Array.from(detail.frames_us),[100000]);
  assert.equal(detail.heard_us.length,0);
  const second = {...args,start_us:4000000,end_us:8000000};
  assert.deepEqual(Array.from((await watch(second)).frames_us),[4100000]);
  const result = await watch({...second,review:true,preview:{timeline_id:'tl',ids:['risk'],from_frame:50}});
  assert.deepEqual(structuredClone(result.preview),{timeline_id:'tl',ids:['risk'],from_frame:50,media_ids:['m']});
  assert.deepEqual(structuredClone(result.heard_us),[[4000000,8000000]]);
  assert.deepEqual(calls,[[1,'frames,audio'],[7,'frames'],[1,'frames'],[1,'frames,audio']]);
  assert.equal(stored.get('video-editor/native-audio-budget-v1').milliseconds,8000);
  await assert.rejects(watch({...args,fps:8}),/configured/);
});

test('second-based audio labels require an audio block and map to the requested source part', async () => {
  const script = name => fs.readFileSync(path.join(__dirname,'../skills/video-editor/scripts/'+name+'.js'),'utf8');
  const stored = new Map([['video-editor/dir','/skill'],['video-editor/native-audio-reader',script('native-audio')]]);
  const part = {media_id:'second',path:'/part',input_duration_us:180000000,input_origin_us:120000000,
                read_start_us:1500000,read_end_us:2000000};
  const ctx = {load:k=>stored.get(k),store:(k,v)=>stored.set(k,v),text(){},audio(){},image(){},tools:{
    async exec_command(){return {exit_code:0,output:JSON.stringify(part)}},
    async mcp__codex_apps__video_understanding_get_metadata(){
      return {structuredContent:{source_ref:'ref',duration_seconds:60,has_audio:true}};
    },
    async mcp__codex_apps__video_understanding_video_view(){
      return {content:[{type:'text',text:'Audio [1.500s, 2.000s]'},{type:'audio',data:'mock'},
                       {type:'text',text:'Audio [1.600s, 1.700s]'}]};
    }
  }};
  const watch=vm.runInNewContext(script('native-media'),ctx);
  const evidence=await watch({path:'/file',start_us:121500000,end_us:122000000,listen:true});
  assert.deepEqual(structuredClone(evidence.heard_us),[[121500000,122000000]]);
});
