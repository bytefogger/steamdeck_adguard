"""Decky bridge: local-only control RPC and explicitly requested public IP tests."""
import asyncio, json, ipaddress, os, pwd

# These fixed HTTPS endpoints are queried only when the user presses Run network test.
# The probe runs as the ordinary deck user from the Decky process, outside the VPN
# service cgroup; otherwise the firewall's VPN-daemon exception could mask a leak.
RUNUSER='/usr/bin/runuser'
CURL='/usr/bin/curl'
PROBE_ENV={'PATH':'/usr/bin:/bin','HOME':'/home/deck','LANG':'C','LC_ALL':'C'}

async def fetch_text(version, url):
    proc=await asyncio.create_subprocess_exec(RUNUSER,'-u','deck','--',CURL,f'-{version}',
        '--silent','--show-error','--fail','--noproxy','*','--proto','=https','--connect-timeout','4','--max-time','7','--max-filesize','32768',url,
        cwd='/home/deck',env=PROBE_ENV,stdin=asyncio.subprocess.DEVNULL,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
    try:
        out,_=await asyncio.wait_for(proc.communicate(),9)
    except asyncio.TimeoutError:
        proc.kill(); await proc.wait();return None
    if proc.returncode:return None
    return out.decode('utf-8','replace').strip()

async def ip_probe(version, direct=False):
    url = 'https://1.1.1.1/cdn-cgi/trace' if direct else ('https://api.ipify.org' if version==4 else 'https://api6.ipify.org')
    text=await fetch_text(version,url)
    if text is None:return None
    if direct:
        text=next((x[3:] for x in text.splitlines() if x.startswith('ip=')), '')
    try:
        ip=ipaddress.ip_address(text)
        return str(ip) if ip.version==version else None
    except ValueError:return None

async def ip_details():
    # The endpoint reports the observed IPv4 and approximate MaxMind metadata.
    # No address or lookup parameters are sent; this runs only on explicit tests.
    text=await fetch_text(4,'https://ipv4.ipleak.net/json/')
    if text is None:return None
    try:
        data=json.loads(text)
        if not isinstance(data,dict) or not isinstance(data.get('ip'),str):return None
        ip=ipaddress.ip_address(data.get('ip',''))
        if ip.version!=4:return None
        result={'ip':str(ip)}
        for src,dst in [('country_name','country'),('city_name','city'),('isp_name','isp')]:
            value=data.get(src)
            if isinstance(value,str):
                result[dst]=''.join(c for c in value if c.isprintable())[:100]
        asn=data.get('as_number')
        if type(asn) is int and 0<asn<2**32:result['asn']=asn
        return result
    except (ValueError,TypeError):return None

async def check_public_ip():
    # If we cannot demonstrate that this process is outside our guard service,
    # refuse to produce a misleading result. Never run the test via guard RPC.
    try:
        with open('/proc/self/cgroup') as f: cgroup=f.read()
        if 'deck-vpn-guard.service' in cgroup or os.geteuid()!=0 or pwd.getpwnam('deck').pw_uid==0:
            raise RuntimeError('IP check must run outside the VPN service as the ordinary deck user.')
        if not (os.path.isfile(RUNUSER) and os.path.isfile(CURL)):
            raise RuntimeError('IP check requires the system runuser and curl commands.')
        values=await asyncio.gather(ip_probe(4),ip_probe(6),ip_probe(4,direct=True),ip_details(),return_exceptions=True)
        if any(isinstance(v,BaseException) for v in values[:3]):
            return {'ok':False,'error':'IP check could not run. Verify curl and runuser are available.'}
        return {'ok':True,'result':{**dict(zip(('ipv4','ipv6','direct'),values[:3])), 'details': None if isinstance(values[3],BaseException) else values[3]}}
    except Exception as e:
        return {'ok':False,'error':str(e)[:200]}

class Plugin:
    async def _main(self):
        pass

    async def rpc(self, op, arg=None):
        if op=='ip':return await check_public_ip()
        if op not in {'state','locations','connect','disconnect','lock','auto','select'}:
            return {'ok':False,'error':'Invalid request.'}
        try:
            reader, writer=await asyncio.wait_for(asyncio.open_unix_connection('/run/deck-vpn-guard/control.sock'),3)
            try:
                writer.write((json.dumps({'op':op,'arg':arg})+'\n').encode()); await writer.drain()
                data=await asyncio.wait_for(reader.readline(),90)
                return json.loads(data)
            finally: writer.close(); await writer.wait_closed()
        except Exception:
            return {'ok':False,'error':'Guard service unavailable. Complete local setup or use recovery.'}
