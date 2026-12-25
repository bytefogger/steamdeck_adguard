import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';

const code=fs.readFileSync(new URL('../dist/index.js',import.meta.url),'utf8')
  .replace('export { index as default };','globalThis.plugin = index;');
const base={ready:true,status:'disconnected',location:'',wanted:false,lock:false,armed:false,auto:false,selected:'',error:''};
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function harness(initial=base) {
  let remote={...initial}, probe={ipv4:null,ipv6:null,direct:null}, changedDuringProbe=null;
  let index=0, hooks=[], effects=[], requests=[], polling, menu=null;const opened=[];
  const createElement=(type,props,...children)=>({type,props:props||{},children});
  const React={
    createElement,
    useState(defaultValue){const i=index++; if(!(i in hooks))hooks[i]=defaultValue;return [hooks[i],value=>{hooks[i]=typeof value==='function'?value(hooks[i]):value;}];},
    useRef(defaultValue){const i=index++;if(!(i in hooks))hooks[i]={current:defaultValue};return hooks[i];},
    useEffect(effect){const i=index++;if(!(i in hooks)){hooks[i]=true;effects.push(effect);}}
  };
  const ctx=vm.createContext({console,SP_REACT:React,
    DFL:{...Object.fromEntries(['PanelSection','PanelSectionRow','ButtonItem','Field','ToggleField','Menu','MenuItem'].map(x=>[x,x])),showContextMenu(tree){menu=tree;}},
    SteamClient:{System:{OpenInSystemBrowser(url){opened.push(url);}}},
    window:{__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit:{
      connect(){return {_version:3,callable(){return async(op,arg)=>{
        requests.push({op,arg});
        if(op==='state')return {ok:true,result:{...remote}};
        if(op==='ip'){if(changedDuringProbe)remote={...remote,...changedDuringProbe};return {ok:true,result:probe};}
        if(op==='locations')return {ok:true,result:{locations:[{location:'DE',label:'Germany · 25 ms'}]}};
        if(op==='connect')remote={...remote,wanted:true,status:'connecting'};
        if(op==='disconnect')remote={...remote,wanted:false,status:'disconnected',location:''};
        if(op==='lock')remote={...remote,lock:arg,armed:arg};
        if(op==='auto')remote={...remote,auto:arg};
        if(op==='select')remote={...remote,selected:arg};
        return {ok:true,result:{...remote}};
      };}};}
    }},setInterval(fn){polling=fn;return 1;},clearInterval(){},Date});
  vm.runInContext(code,ctx);
  const component=ctx.plugin().content.type;
  const render=()=>{
    index=0;let tree=component();
    while(effects.length)effects.shift()();
    function expand(node){if(!node||typeof node!=='object')return node;
      if(typeof node.type==='function')return expand(node.type(node.props));
      return {...node,children:node.children.map(expand)};}
    return expand(tree);
  };
  const flatten=(tree)=>tree&&typeof tree==='object'?[tree,...tree.children.flatMap(flatten)]:[];
  const texts=(tree)=>tree&&typeof tree==='object'?tree.children.map(texts).join(' '):(typeof tree==='string'?tree:'');
  const find=(tree,kind,label)=>flatten(tree).find(n=>n.type===kind&&(n.props.label===label||texts(n)===label));
  const click=async(label)=>{const n=find(render(),'ButtonItem',label);assert.ok(n,label);n.props.onClick();await tick();return render();};
  const start=async()=>{render();await tick();return render();};
  return {start,render,find,click,texts,requests,opened,menu:()=>menu,remote:next=>{remote={...remote,...next};},poll:async()=>{polling();await tick();return render();},setProbe:value=>{probe=value;},changeDuringProbe:value=>{changedDuringProbe=value;}};
}
test('real disconnected state is distinct from desired connection',async()=>{
  const x=harness();let ui=await x.start();
  assert.match(x.texts(ui),/Disconnected/);
  assert.ok(x.find(ui,'ButtonItem','Connect'));
  ui=await x.click('Connect');
  assert.match(x.texts(ui),/Connecting/);
  assert.ok(x.find(ui,'ButtonItem','Cancel connection'));
  ui=await x.click('Cancel connection');
  assert.match(x.texts(ui),/Disconnected/);
  assert.equal(x.requests.at(-1).op,'disconnect');
});
test('externally connected tunnel gets Disconnect control even without wanted flag',async()=>{
  const x=harness({...base,status:'connected',location:'Frankfurt'});
  const ui=await x.start();assert.match(x.texts(ui),/Connected.*Frankfurt/);
  assert.ok(x.find(ui,'ButtonItem','Disconnect'));
});
test('server menu loads fresh locations on every opening and selection uses existing RPC',async()=>{
  const x=harness();await x.start();await x.click('Select server…');
  assert.equal(x.requests.at(-1).op,'locations');
  const menu=x.menu();
  const germany=x.find(menu,'MenuItem','Germany · 25 ms');
  assert.ok(germany);germany.props.onSelected();await tick();
  assert.equal(x.requests.at(-1).op,'select');assert.equal(x.requests.at(-1).arg,'DE');
  await x.click('Select server…');assert.equal(x.requests.filter(r=>r.op==='locations').length,2);
  assert.ok(!x.find(x.render(),'ButtonItem','Load locations'));
  x.find(x.render(),'ToggleField','Connect at boot').props.onChange(true);await tick();
  assert.equal(x.requests.at(-1).op,'auto');assert.equal(x.requests.at(-1).arg,true);
});
test('kill switch requires explicit disable confirmation',async()=>{
  const x=harness({...base,lock:true,armed:true});await x.start();
  await x.click('Turn off kill switch…');assert.equal(x.requests.length,1);
  await x.click('Cancel');assert.equal(x.requests.length,1);
  await x.click('Turn off kill switch…');const ui=await x.click('Disable kill switch');
  assert.equal(x.requests.at(-1).op,'lock');assert.equal(x.requests.at(-1).arg,false);
  assert.match(x.texts(ui),/Kill switch off/);
});
test('failed rule verification stays visibly distinct from active rules',async()=>{
  const x=harness({...base,lock:true,armed:false});const ui=await x.start();
  assert.match(x.texts(ui),/Kill switch unverified/);
  assert.match(x.texts(ui),/Do not rely on the kill switch/);
});
test('on-demand IP results warn if traffic observed while disconnected and guard active',async()=>{
  const x=harness({...base,lock:true,armed:true});await x.start();
  x.setProbe({ipv4:'203.0.113.8',ipv6:null,direct:null});
  const ui=await x.click('Run network test');
  assert.match(x.texts(ui),/Traffic detected with VPN disconnected/);
  assert.match(x.texts(ui),/203\.0\.113\.8/);
});
test('network change during probe means results require recheck',async()=>{
  const x=harness({...base,lock:true,armed:true});await x.start();
  x.changeDuringProbe({status:'connected',wanted:true,location:'Berlin'});
  const ui=await x.click('Run network test');
  assert.match(x.texts(ui),/Network changed; recheck/);
  assert.doesNotMatch(x.texts(ui),/All four probes unavailable in this check/);
});
test('three blocked probes shown as this check only; no promotional boilerplate',async()=>{
  const x=harness({...base,lock:true,armed:true});await x.start();
  const ui=await x.click('Run network test');
  assert.match(x.texts(ui),/All four probes unavailable in this check/);
  assert.doesNotMatch(x.texts(ui),/Experimental|Official CLI|telemetry/);
});

test('IP details show country, city, provider and ASN; external button opens fixed page only',async()=>{
  const x=harness({...base,status:'connected',wanted:true});await x.start();
  x.setProbe({ipv4:'203.0.113.8',ipv6:null,direct:'203.0.113.8',details:{ip:'203.0.113.8',city:'Frankfurt',country:'Germany',isp:'Example Network',asn:64500}});
  const ui=await x.click('Run network test');
  assert.match(x.texts(ui),/Frankfurt, Germany/);
  assert.match(x.texts(ui),/Example Network · AS64500/);
  await x.click('Open IP / DNS leak test ↗');
  assert.deepEqual(x.opened,['https://ipleak.net/']);
});
test('baseline comparison warns on any matching IP',async()=>{
  const x=harness();await x.start();
  x.setProbe({ipv4:'203.0.113.8',ipv6:'2001:db8::1',direct:'203.0.113.8'});
  assert.match(x.texts(await x.click('Run network test')),/Baseline saved/);
  x.remote({status:'connected',wanted:true,location:'Berlin'});await x.poll();
  x.setProbe({ipv4:'198.51.100.8',ipv6:'2001:db8::1',direct:'198.51.100.8'});
  assert.match(x.texts(await x.click('Run network test')),/Possible leak/);
  x.setProbe({ipv4:'198.51.100.8',ipv6:null,direct:'198.51.100.8'});
  assert.match(x.texts(await x.click('Run network test')),/Public IP differs/);
});
test('fourth probe alone identifies reachable internet while guard active',async()=>{
  const x=harness({...base,lock:true,armed:true});await x.start();
  x.setProbe({ipv4:null,ipv6:null,direct:null,details:{ip:'203.0.113.9'}});
  const ui=await x.click('Run network test');
  assert.match(x.texts(ui),/Traffic detected with VPN disconnected/);
  assert.doesNotMatch(x.texts(ui),/All four probes unavailable/);
});
