#!/usr/bin/env python3
"""Local root service. No network client except the manually verified official CLI."""
import asyncio, json, os, re, socket, stat, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path('/home/.deck-vpn-guard')
PREF = ROOT / 'settings.json'
CLI = ROOT / 'adguardvpn-cli'
PROFILE = ROOT / 'profile'
SOCKET = Path('/run/deck-vpn-guard/control.sock')
NFT = '/usr/bin/nft'
TABLE = 'deck_vpn_guard'
UNIT = 'system.slice/deck-vpn-guard.service'
TUN = 'deckvpn0'
DEFAULTS = {'lock': False, 'auto': False, 'location': ''}
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
CONNECTED = re.compile(r'Connected to\s+(.+?)\s+in\s+TUN\s+mode', re.I)
RECOVERING = re.compile(r'connection lost|waiting to reconnect|reconnecting|VPN is starting', re.I)


def clean_prefs(value):
    if not isinstance(value, dict) or set(value) != set(DEFAULTS):
        raise ValueError('Invalid settings; use the local recovery script.')
    if type(value['lock']) is not bool or type(value['auto']) is not bool:
        raise ValueError('Invalid settings flags.')
    location = value['location']
    if not isinstance(location, str) or len(location) > 80 or any(ord(c)<32 for c in location) or location.startswith('-'):
        raise ValueError('Invalid VPN location.')
    return dict(value)


def read_prefs():
    return clean_prefs(json.loads(PREF.read_text()))


def write_prefs(value):
    data = clean_prefs(value)
    with tempfile.NamedTemporaryFile(mode='w', dir=ROOT, delete=False) as f:
        name = f.name
        json.dump(data, f)
        f.flush(); os.fsync(f.fileno())
    os.chmod(name, 0o600)
    os.replace(name, PREF)
    d = os.open(ROOT, os.O_DIRECTORY)
    try: os.fsync(d)
    finally: os.close(d)


def rules(existing=False):
    prefix = f'delete table inet {TABLE}\n' if existing else ''
    return prefix + f'''table inet {TABLE} {{
 chain output {{
  type filter hook output priority -150; policy drop;
  oifname "lo" accept
  oifname "{TUN}" accept
  socket cgroupv2 level 2 "{UNIT}" accept
  ip daddr {{ 255.255.255.255, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16 }} udp sport 68 udp dport 67 accept
  ip6 daddr {{ fe80::/10, ff02::/16 }} udp sport 546 udp dport 547 accept
  ip6 daddr {{ fe80::/10, ff02::/16 }} icmpv6 type {{ nd-router-solicit, nd-neighbor-solicit, nd-neighbor-advert }} accept
 }}
 chain forward {{
  type filter hook forward priority -150; policy drop;
 }}
}}
'''


def nft(*args, data=None):
    result = subprocess.run([NFT, *args], input=data, text=True, capture_output=True, timeout=12, check=False)
    if result.returncode:
        raise RuntimeError('Firewall command failed: ' + result.stderr.strip()[:350])
    return result.stdout.strip()


def present():
    return f'table inet {TABLE}' in nft('list', 'tables').splitlines()


def snapshot():
    # Stateless output omits changing counters; the entire dedicated table is checked.
    return nft('-s', 'list', 'table', 'inet', TABLE)


def arm():
    script = rules(present())
    nft('-c', '-f', '-', data=script)
    nft('-f', '-', data=script)  # netlink transaction: change is atomic, no flush gap
    return snapshot()


def disarm():
    if present(): nft('delete', 'table', 'inet', TABLE)


def cli_environment():
    return {'PATH': '/usr/bin:/usr/sbin:/bin:/sbin', 'HOME': str(ROOT),
            'AGVPN_CLI_DATA_PATH': str(PROFILE), 'XDG_DATA_HOME': str(ROOT), 'LANG': 'C.UTF-8', 'LC_ALL':'C.UTF-8', 'TERM':'dumb','NO_COLOR':'1'}


async def cli(*args, timeout=15):
    proc = await asyncio.create_subprocess_exec(str(CLI), *args, env=cli_environment(), cwd=str(ROOT), start_new_session=True,
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try: out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill(); await proc.wait(); raise RuntimeError('Official CLI timed out.')
    return proc.returncode, ANSI.sub('', out.decode('utf-8','replace'))


def parse_status(code, output, interface_exists):
    if code == 0 and not RECOVERING.search(output):
        match = CONNECTED.search(' '.join(output.split()))
        if match and interface_exists and (not re.search(r'\brunning on\s+', output, re.I) or f'running on {TUN}' in output):
            return 'connected', match.group(1)[:80]
    if RECOVERING.search(output): return 'connecting', ''
    if 'VPN is disconnected' in output or code == 11: return 'disconnected', ''
    return 'unknown', ''


def parse_locations(output):
    results = []
    for line in output.splitlines():
        cols = re.split(r'\s{2,}', line.strip())
        if len(cols) < 3 or not re.fullmatch(r'[A-Z]{2}', cols[0]) or cols[0]=='IS' and cols[1].lower().startswith('country'):
            continue
        city = cols[2][:80]
        if city and not city.startswith('-') and not any(ord(c)<32 for c in city):
            results.append({'location':city, 'label':f'{cols[1]} · {city}' + (f' ({cols[3]})' if len(cols)>3 else '')})
    return results[:250]


class Controller:
    def __init__(self):
        self.prefs = read_prefs()
        self.wanted = self.prefs['auto']
        self.expected_rules = None
        self.status = 'disconnected'
        self.location = ''
        self.error = ''
        self.lock = asyncio.Lock()
        self.retry_at = 0

    def initialize_firewall(self):
        if self.prefs['lock']:
            self.expected_rules = arm()
        else:
            disarm()

    def ensure_firewall(self):
        if self.prefs['lock']:
            if not present() or snapshot() != self.expected_rules:
                self.expected_rules = arm()
                self.error = 'Firewall was changed externally and restored. Re-test for leaks.'
        elif present():
            # Never silently remove a blocking rule in response to an inconsistent state.
            raise RuntimeError('Unexpected firewall rule. Use Disable guard or local recovery.')

    async def refresh(self):
        # The reference plugin obtains the real daemon state from the CLI, not
        # the lifespan of the foreground connect command. Do not retain stale green state.
        try:
            code, out = await cli('status', timeout=12)
            self.status, self.location = parse_status(code, out, Path('/sys/class/net',TUN).exists())
        except Exception:
            self.status, self.location = 'unknown', ''
        return self.status

    async def stop(self):
        rc, _ = await cli('disconnect', timeout=30)
        await self.refresh()
        if self.status != 'disconnected':
            self.error = f'Official CLI disconnect could not be confirmed (exit {rc}).'

    async def start(self):
        self.ensure_firewall()
        # Retain strict dedicated profile settings required for the independent guard.
        for args in [('config','set-mode','TUN'), ('config','set-tun-device-name',TUN),
                     ('config','set-tun-device-name-use-existing','off'), ('config','set-tun-routing-mode','AUTO'),
                     ('config','set-change-system-dns','on'), ('site-exclusions','mode','general'),
                     ('site-exclusions','clear')]:
            rc, _ = await cli(*args)
            if rc: raise RuntimeError(f'CLI setup command {args[1]} failed ({rc}). Check login and CLI version.')
        # gomburger/decky-adguard-vpn v0.9.1: normal CLI background connect +
        # status polling. IPv4 outer transport is forced because the user's IPv6
        # endpoint health check timed out. The fork inherits this service's cgroup.
        args = ['connect','-y','-4']
        args += ['-l', self.prefs['location']] if self.prefs['location'] else ['-f']
        self.status, self.location = 'connecting', ''
        rc, _ = await cli(*args, timeout=90)
        await self.refresh()
        if self.status == 'connected': self.error = ''
        elif self.status != 'connecting': self.error = f'Official CLI connection not confirmed (exit {rc}).'

    def state(self):
        # Never claim the rule is installed based merely on a preference.
        try: armed = bool(self.expected_rules and present() and snapshot()==self.expected_rules)
        except Exception: armed = False
        current = self.status
        return {'ready': True, 'status': current, 'location': self.location if current=='connected' else '',
                'wanted':(self.wanted or current in ('connected','connecting')),'lock':self.prefs['lock'],'armed':armed,'auto':self.prefs['auto'],
                'selected':self.prefs['location'],'error':self.error}

    async def request(self, req):
        if not isinstance(req,dict): raise ValueError('Invalid request.')
        op = req.get('op'); arg = req.get('arg')
        if op == 'state': return self.state()
        if op == 'locations':
            code, out = await cli('list-locations', timeout=60)
            if code: raise RuntimeError('Could not load VPN locations. Check your login and internet.')
            return {'locations':parse_locations(out)}
        if op == 'disconnect':
            self.wanted = False; self.error = ''
            await self.stop()
        elif op == 'connect':
            self.wanted = True; self.retry_at = 0; self.error = ''
        elif op == 'select':
            next_prefs = clean_prefs({**self.prefs, 'location':arg})
            write_prefs(next_prefs); self.prefs = next_prefs
            if self.wanted: await self.stop(); self.retry_at = 0
        elif op == 'auto':
            if type(arg) is not bool: raise ValueError('Invalid auto-connect value.')
            next_prefs = {**self.prefs,'auto':arg}; write_prefs(next_prefs); self.prefs = next_prefs
        elif op == 'lock':
            if type(arg) is not bool: raise ValueError('Invalid guard value.')
            if arg:
                # Install and verify first. Failure must not falsely show an active guard.
                self.expected_rules = arm()
                next_prefs = {**self.prefs,'lock':True}; write_prefs(next_prefs); self.prefs = next_prefs
            else:
                next_prefs = {**self.prefs,'lock':False}; write_prefs(next_prefs); self.prefs = next_prefs
                disarm(); self.expected_rules = None
            self.error = ''
        else: raise ValueError('Unknown action.')
        return self.state()

    async def loop(self):
        while True:
            async with self.lock:
                self.ensure_firewall()
                now = asyncio.get_running_loop().time()
                await self.refresh()
                if self.wanted and self.status not in ('connected','connecting') and now >= self.retry_at:
                    self.retry_at = now + 30
                    try: await self.start()
                    except Exception as e: self.error=str(e); self.status='unknown'
            await asyncio.sleep(2)


def ready():
    name = os.environ.get('NOTIFY_SOCKET')
    if not name: raise RuntimeError('Run guard through its systemd unit.')
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
        s.connect('\0'+name[1:] if name.startswith('@') else name)
        s.sendall(b'READY=1')


async def serve():
    if os.geteuid()!=0 or f'0::/{UNIT}' not in Path('/proc/self/cgroup').read_text().splitlines():
        raise RuntimeError('Wrong service cgroup; refusing to run.')
    controller=Controller(); controller.initialize_firewall()
    SOCKET.unlink(missing_ok=True)
    async def handle(reader,writer):
        try:
            raw=await asyncio.wait_for(reader.readline(),5)
            request=json.loads(raw)
            if isinstance(request,dict) and request.get('op')=='state':
                result=controller.state()
            else:
                async with controller.lock:
                    result=await controller.request(request)
            response={'ok':True,'result':result}
        except Exception as exc: response={'ok':False,'error':str(exc)[:400]}
        try:
            writer.write((json.dumps(response)+'\n').encode()); await writer.drain()
        finally: writer.close(); await writer.wait_closed()
    server=await asyncio.start_unix_server(handle,path=str(SOCKET),limit=4096)
    os.chmod(SOCKET,0o600); ready()
    async with server:
        await controller.loop()

if __name__=='__main__':
    asyncio.run(serve())
