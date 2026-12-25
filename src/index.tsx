import { definePlugin, callable } from '@decky/api';
import { ButtonItem, Field, PanelSection, PanelSectionRow, ToggleField, showContextMenu, Menu, MenuItem } from '@decky/ui';
import { createElement, useEffect, useRef, useState } from 'react';
const h: any = createElement;
const call = callable<[string, unknown?], any>('rpc');
type State = {ready:boolean;status:string;location:string;wanted:boolean;lock:boolean;armed:boolean;auto:boolean;selected:string;error:string};
type Location = {location:string;label:string};
type IPDetails = {ip:string;country?:string;city?:string;isp?:string;asn?:number};
type Probe = {ipv4:string|null;ipv6:string|null;direct:string|null;details?:IPDetails|null;state:State|null;changed:boolean;time:string;elapsed:number};
const addresses = (probe:Probe) => [probe.ipv4,probe.ipv6,probe.direct,probe.details?.ip].filter((v):v is string=>!!v);
const externalURL='https://ipleak.net/';

const colors = {green:'#84e6ae', amber:'#ffd080', red:'#ff9494', muted:'#b9c9d6', white:'#f0f7fc'};
const sameNetwork = (a:State|null,b:State|null) => !!a && !!b &&
  a.status===b.status && a.location===b.location && a.wanted===b.wanted &&
  a.armed===b.armed && a.lock===b.lock && a.selected===b.selected;
const Shield = ({color=colors.muted, size=34, checked=false}:{color?:string;size?:number;checked?:boolean}) =>
  h('svg',{width:size,height:size,viewBox:'0 0 32 32',fill:'none','aria-hidden':true,style:{flexShrink:0}},
    h('path',{d:'M16 3 27 7v8c0 6-4.5 10.5-11 14C9.5 25.5 5 21 5 15V7L16 3Z',stroke:color,strokeWidth:2.2,strokeLinejoin:'round'}),
    checked ? h('path',{d:'m10.5 15.5 3.5 3.5 7.5-8',stroke:color,strokeWidth:2.4,strokeLinecap:'round',strokeLinejoin:'round'}) :
    h('path',{d:'M12 16h8',stroke:color,strokeWidth:2.4,strokeLinecap:'round'}));
const row=(key:string,child:any)=>h(PanelSectionRow,{key},child);
const note=(key:string,msg:string,color=colors.muted)=>row(key,h('div',{style:{
  fontSize:12,color,lineHeight:'17px',overflowWrap:'anywhere',padding:'2px 0'
}},msg));
const badge=(label:string,color:string)=>h('span',{style:{display:'inline-flex',alignItems:'center',gap:6,
  color,fontSize:11,fontWeight:700,letterSpacing:'.3px',background:'rgba(0,0,0,.24)',
  padding:'5px 8px',borderRadius:5}},h('span',{'aria-hidden':true,style:{
    width:7,height:7,borderRadius:'50%',background:color,flexShrink:0}},null),label);
const button=(key:string,label:string,onClick:()=>void,disabled:boolean)=>row(key,h(ButtonItem,{layout:'below',disabled,onClick},label));
function StatusCard({state,busy}:{state:State|null;busy:string}) {
  const connected=state?.status==='connected';
  const inFlight=state?.status==='connecting'||(state?.status==='disconnected'&&state.wanted);
  const title=!state?'Unavailable':connected?'Connected':inFlight?'Connecting…':state.status==='disconnected'?'Disconnected':'Status unknown';
  const color=connected?colors.green:inFlight||!state||state.status==='unknown'?colors.amber:colors.muted;
  const guard=state?.armed?'Kill switch on':state?.lock?'Kill switch unverified':'Kill switch off';
  const guardColor=state?.armed?colors.green:state?.lock?colors.red:colors.muted;
  const detail=connected?(state?.location||'VPN tunnel active'):!state?'Waiting for VPN service':
    inFlight?'Waiting for tunnel':state.status==='disconnected'?(state.armed?'Ordinary internet blocked by rules':'VPN tunnel inactive'):'Connection not confirmed';
  return h('div',{style:{boxSizing:'border-box',width:'100%',padding:'15px 13px 13px',
    border:'1px solid rgba(152,185,208,.26)',borderLeft:'3px solid '+color,borderRadius:9,
    background:'linear-gradient(135deg, rgba(28,60,78,.95), rgba(15,27,42,.94))',
    margin:'2px 0 4px',overflow:'hidden'}},
    h('div',{style:{display:'flex',gap:11,alignItems:'center'}},h(Shield,{color,checked:connected}),
      h('div',{style:{minWidth:0,flex:1}},
        h('div',{style:{color,fontSize:22,fontWeight:700,lineHeight:'26px'}},title),
        h('div',{style:{color:colors.muted,fontSize:12,marginTop:4,lineHeight:'16px',overflowWrap:'anywhere'}},detail))),
    h('div',{style:{display:'flex',flexWrap:'wrap',gap:5,marginTop:12}},
      badge(!state?'Guard unknown':guard,!state?colors.amber:guardColor),
      state?badge(state.auto?'Auto-connect on':'Auto-connect off',state.auto?colors.green:colors.muted):null),
    busy ? h('div',{role:'status',style:{color:colors.amber,marginTop:10,fontSize:12}},busy) : null);
}
function Panel() {
  const [state,setState]=useState<State|null>(null);
  const [busy,setBusy]=useState('');
  const [error,setError]=useState('');
  const [serviceError,setServiceError]=useState('');
  const [baseline,setBaseline]=useState<Probe|null>(null);
  const [confirm,setConfirm]=useState(false);
  const [probe,setProbe]=useState<Probe|null>(null);
  const running=useRef(false), polling=useRef(false), epoch=useRef(0), mounted=useRef(true);
  const refresh=async()=>{
    if(running.current||polling.current)return;
    polling.current=true;const version=epoch.current;
    try {
      const r=await call('state');
      if(!mounted.current||version!==epoch.current)return;
      if(r.ok){setState(r.result);setServiceError('');}
      else{setState(null);setServiceError(r.error||'Service unavailable.');}
    } catch {if(mounted.current&&version===epoch.current){setState(null);setServiceError('Service unavailable.');}}
    finally{polling.current=false;}
  };
  useEffect(()=>{mounted.current=true;void refresh();const id=setInterval(()=>void refresh(),2500);
    return()=>{mounted.current=false;clearInterval(id);};},[]);
  const run=async(op:string,arg?:unknown)=>{
    if(running.current)return;running.current=true;epoch.current++;
    const labels:Record<string,string>={connect:'Connecting…',disconnect:'Disconnecting…',locations:'Loading servers…',
      select:'Changing server…',auto:'Saving setting…',lock:'Updating kill switch…',ip:'Testing network…'};
    setBusy(labels[op]||'Working…');setError('');
    try {
      if(op==='ip'){
        const started=Date.now();
        setProbe(null);
        const before=await call('state');
        if(!mounted.current)return;
        if(!before.ok){setState(null);setServiceError(before.error||'Service unavailable.');return;}
        const r=await call('ip');
        if(!mounted.current)return;
        if(!r.ok){setError(r.error||'IP check failed.');return;}
        const after=await call('state');
        if(!mounted.current)return;
        const now=after.ok?after.result:null;
        setState(now);setServiceError(after.ok?'':after.error||'Service unavailable.');
        const result:Probe={...r.result,state:before.result,changed:!sameNetwork(before.result,now),time:new Date().toLocaleTimeString(),elapsed:Date.now()-started};
        setProbe(result);
        if(!result.changed&&result.state?.status==='disconnected'&&!result.state.wanted&&!result.state.armed&&!result.state.lock&&addresses(result).length)setBaseline(result);
      } else {
        const r=await call(op,arg);
        if(!mounted.current)return;
        if(!r.ok){setError(r.error||'Request failed.');return;}
        setState(r.result);setServiceError('');setProbe(null);
      }
    } catch {if(mounted.current)setError('Request failed. Try again.');}
    finally{running.current=false;if(mounted.current)setBusy('');}
  };
  // One activation always fetches a fresh list and opens the native gamepad menu.
  const openLocations=async(e?:MouseEvent)=>{
    if(running.current||!state)return;
    const parent=e?.currentTarget||e?.target||undefined;
    running.current=true;epoch.current++;setBusy('Loading servers…');setError('');
    let list:Location[]=[];
    try {
      const r=await call('locations');
      if(!mounted.current)return;
      if(r.ok&&Array.isArray(r.result.locations))list=r.result.locations;
      else setError(r.error||'Unable to load locations.');
    }catch{if(mounted.current)setError('Unable to load locations.');}
    finally{running.current=false;if(mounted.current)setBusy('');}
    if(!mounted.current)return;
    try{
      const items=[{location:'',label:'Fastest available'},...list];
      if(state.selected&&!items.some(x=>x.location===state.selected))items.push({location:state.selected,label:state.selected});
      const unique=items.filter((x,i)=>items.findIndex(y=>y.location===x.location)===i);
      showContextMenu(h(Menu,{label:'Select server'},...unique.map(x=>h(MenuItem,{key:x.location,selected:x.location===state.selected,onSelected:()=>void run('select',x.location)},x.label))),parent);
    }catch{setError('Could not open location menu. Try again.');}
  };
  const openExternal=()=>{
    try { SteamClient.System.OpenInSystemBrowser(externalURL); }
    catch {setError('Open https://ipleak.net/ in your browser.');}
  };
  const disabled=!!busy;
  const parts:any[]=[h(PanelSection,{key:'status',title:'CONNECTION'},
    row('hero',h(StatusCard,{state,busy})),
    state?button('connect',state.status==='connected'?'Disconnect':state.wanted||state.status==='connecting'?'Cancel connection':'Connect',
      ()=>void run(state.wanted||state.status==='connected'||state.status==='connecting'?'disconnect':'connect'),disabled):null,
    serviceError?note('service-error',serviceError,colors.red):null,
    state?.error?note('vpn-error',state.error,colors.amber):null,
    error?note('request-error',error,colors.red):null
  )];
  if(state){
    parts.push(h(PanelSection,{key:'servers',title:'SERVER'},
      row('select',h(ButtonItem,{layout:'below',label:'Location',description:state.selected||'Fastest available',disabled,onClick:(e:MouseEvent)=>void openLocations(e)},'Select server…'))));
    const protection:any[]=[
      row('auto',h(ToggleField,{label:'Connect at boot',description:'Reconnect automatically',checked:state.auto,disabled,onChange:(v:boolean)=>void run('auto',v)})),
      row('guard-state',h(Field,{label:'Kill switch',description:state.armed?'Rules active':state.lock?'Rules not verified':'Off'}))
    ];
    if(state.armed||state.lock){
      if(state.lock&&!state.armed)protection.push(note('guard-warning','Firewall rules are not verified. Do not rely on the kill switch.',colors.red));
      else protection.push(note('guard-note','Disconnecting the VPN blocks ordinary internet. Test below.'));
      if(confirm){
        protection.push(note('confirm','Disabling allows traffic outside the VPN.',colors.amber),
          button('disable','Disable kill switch',()=>{setConfirm(false);void run('lock',false);},disabled),
          button('cancel','Cancel',()=>setConfirm(false),disabled));
      }else protection.push(button('ask','Turn off kill switch…',()=>setConfirm(true),disabled));
    }else{
      protection.push(button('enable','Enable kill switch',()=>void run('lock',true),disabled));
    }
    parts.push(h(PanelSection,{key:'protection',title:'PROTECTION'},...protection));
    const checks:any[]=[button('probe',busy==='Testing network…'?'Testing network…':'Run network test',()=>void run('ip'),disabled),
      button('external','Open IP / DNS leak test ↗',openExternal,disabled),
      note('privacy','Tests contact ipify, Cloudflare and IPLeak on demand.')];
    if(probe){
      const stale=probe.changed||!sameNetwork(probe.state,state);
      const reachable=addresses(probe).length;
      checks.push(note('test-time',`Checked ${probe.time} · ${(probe.elapsed/1000).toFixed(1)} s`,stale?colors.amber:colors.muted));
      if(stale)checks.push(note('stale','Network changed; recheck.',colors.amber));
      else if(probe.state?.armed&&probe.state.status==='disconnected'&&!probe.state.wanted){
        checks.push(reachable?note('result','Traffic detected with VPN disconnected. Do not rely on the kill switch.',colors.red):
          note('result','All four probes unavailable in this check. Repeat on reconnect.',colors.green));
      }else if(probe.state?.status==='connected'){
        if(!reachable)checks.push(note('result','VPN connected, but no public IP reachable.',colors.red));
        else if(baseline){
          const original=new Set(addresses(baseline));
          const now=addresses(probe);
          const matches=now.some(ip=>original.has(ip));
          const comparable=now.some(ip=>[...original].some(old=>old.includes(':')===ip.includes(':')));
          checks.push(matches?note('result','A public IP matches your non-VPN baseline. Possible leak.',colors.red):
            comparable?note('result','Public IP differs from recorded baseline. Not a full leak audit.',colors.green):
            note('result','Baseline has no matching IP version to compare.',colors.amber));
        }else checks.push(note('result','Public internet reachable. Run a test with VPN and kill switch off to capture a comparison baseline.',colors.muted));
      }else if(probe.state?.status==='disconnected'&&!probe.state.wanted&&!probe.state.lock&&!probe.state.armed&&reachable){
        checks.push(note('result','Baseline saved for this panel. Connect VPN and test again.',colors.green));
      }
      if(probe.details){
        const d=probe.details;
        if(d.country||d.city||d.isp||d.asn)checks.push(row('exit-info',h('div',{style:{padding:'9px',background:'rgba(0,0,0,.24)',borderRadius:6,width:'100%',boxSizing:'border-box',overflowWrap:'anywhere'}},
          h('div',{style:{fontSize:11,color:colors.muted,marginBottom:4}},'APPROXIMATE IPv4 EXIT'),
          h('div',{style:{fontSize:17,fontWeight:700,color:colors.white}},[d.city,d.country].filter(Boolean).join(', ')||'Location unknown'),
          h('div',{style:{fontSize:12,color:colors.muted,marginTop:4}},[d.isp,d.asn?'AS'+d.asn:''].filter(Boolean).join(' · ')||'Provider unavailable'),
          h('div',{style:{fontSize:12,color:colors.muted,marginTop:4}},d.ip))));
      }
      for(const [label,value] of [['IPv4',probe.ipv4],['IPv6',probe.ipv6],['Direct IPv4 (no DNS)',probe.direct]] as const){
        checks.push(row(label,h('div',{style:{padding:'6px 9px',background:'rgba(0,0,0,.16)',borderRadius:5,width:'100%',boxSizing:'border-box'}},
          h('div',{style:{fontSize:11,color:colors.muted,marginBottom:3}},label),
          h('div',{style:{fontSize:13,fontWeight:600,color:colors.white,overflowWrap:'anywhere'}},value||'Blocked / unavailable'))));
      }
      if(probe.ipv4&&probe.direct&&probe.ipv4!==probe.direct)
        checks.push(note('different','IPv4 probes detected different addresses. Check routing on IPLeak.',colors.amber));
      if(!probe.details)checks.push(note('details-missing','Exit details unavailable.',colors.muted));
    }
    parts.push(h(PanelSection,{key:'checks',title:'NETWORK CHECK'},...checks));
  }
  return h('div',null,...parts);
}
export default definePlugin(()=>({name:'Deck VPN Guard',content:h(Panel,null),icon:h(Shield,{size:20})}));
