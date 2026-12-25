import sys, tempfile, unittest, asyncio, json, os
from pathlib import Path
from unittest.mock import patch, AsyncMock, Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'service'))
import guard

class RulesTests(unittest.TestCase):
    def test_strict_rules(self):
        data=guard.rules()
        self.assertIn('table inet deck_vpn_guard',data)
        self.assertEqual(data.count('policy drop;'),2)
        self.assertIn('oifname "deckvpn0" accept',data)
        self.assertIn('socket cgroupv2 level 2 "system.slice/deck-vpn-guard.service" accept',data)
        self.assertNotIn('ct state established',data)
        self.assertNotIn('meta skuid 0',data)
        self.assertNotIn('flush ruleset',data)
        self.assertNotIn('udp dport 53 accept',data)
        self.assertTrue(guard.rules(True).startswith('delete table inet deck_vpn_guard\n'))
    def test_check_then_atomic_commit(self):
        with patch.object(guard,'present',return_value=True),patch.object(guard,'nft') as nft:
            nft.side_effect=['','','verified table']
            self.assertEqual(guard.arm(),'verified table')
            a,b,c=nft.call_args_list
            self.assertEqual(a.args,('-c','-f','-'))
            self.assertEqual(b.args,('-f','-'))
            self.assertEqual(a.kwargs['data'],b.kwargs['data'])
    def test_failed_check_no_commit(self):
        with patch.object(guard,'present',return_value=False),patch.object(guard,'nft',side_effect=RuntimeError('unsupported')) as nft:
            with self.assertRaises(RuntimeError): guard.arm()
            self.assertEqual(nft.call_count,1)
    def test_invalid_settings(self):
        for bad in [{},{'lock':'false','auto':False,'location':''},{'lock':True,'auto':False,'location':'--bad'},{'lock':False,'auto':False,'location':'\n'}]:
            with self.assertRaises(ValueError): guard.clean_prefs(bad)
    def test_status_positive_only_with_tunnel(self):
        s='Connected to Frankfurt in TUN mode, running on deckvpn0'
        self.assertEqual(guard.parse_status(0,s,True),('connected','Frankfurt'))
        self.assertNotEqual(guard.parse_status(0,s,False)[0],'connected')
        self.assertNotEqual(guard.parse_status(1,s,True)[0],'connected')
        self.assertEqual(guard.parse_status(0,'Connection lost; '+s,True)[0],'connecting')
        self.assertEqual(guard.parse_status(11,'not logged in',False)[0],'disconnected')
        self.assertEqual(guard.parse_status(0,'Connected to X in SOCKS mode',True)[0],'unknown')
    def test_locations(self):
        data='ISO  Country  City  Ping\nDE  Germany  Frankfurt  31 ms\nIS  Iceland  Reykjavik  90 ms\nUS  United States  New York  100 ms\nXX  country  --bad  1'
        self.assertEqual([x['location'] for x in guard.parse_locations(data)],['Frankfurt','Reykjavik','New York'])

class ControllerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name); prefs=root/'settings.json'; prefs.write_text(json.dumps(guard.DEFAULTS))
        self.enterContext(patch.object(guard,'ROOT',root)); self.enterContext(patch.object(guard,'PREF',prefs))
        self.cli=self.enterContext(patch.object(guard,'cli',new_callable=AsyncMock,return_value=(0,'VPN is disconnected')))
        self.present=self.enterContext(patch.object(guard,'present',return_value=False))
        self.snapshot=self.enterContext(patch.object(guard,'snapshot',return_value='guard rules'))
        self.arm=self.enterContext(patch.object(guard,'arm',return_value='guard rules'))
        self.disarm=self.enterContext(patch.object(guard,'disarm'))
        self.c=guard.Controller()
    async def test_auto_persistence(self):
        await self.c.request({'op':'auto','arg':True})
        self.assertTrue(guard.Controller().wanted)
    async def test_connect_disconnect_does_not_remove_firewall(self):
        await self.c.request({'op':'lock','arg':True}); self.present.return_value=True
        await self.c.request({'op':'connect'}); self.assertTrue(self.c.wanted)
        result=await self.c.request({'op':'disconnect'})
        self.assertTrue(result['armed']); self.assertFalse(result['wanted']); self.disarm.assert_not_called()
    async def test_explicit_disable(self):
        await self.c.request({'op':'lock','arg':True}); await self.c.request({'op':'lock','arg':False})
        self.disarm.assert_called_once(); self.assertFalse(guard.read_prefs()['lock'])
    async def test_enable_failure_not_reported(self):
        self.arm.side_effect=RuntimeError('unsupported')
        with self.assertRaises(RuntimeError): await self.c.request({'op':'lock','arg':True})
        self.assertFalse(guard.read_prefs()['lock']); self.assertFalse(self.c.state()['armed'])
    async def test_modified_rules_not_reported_and_restored(self):
        await self.c.request({'op':'lock','arg':True}); self.present.return_value=True; self.snapshot.return_value='modified'
        self.assertFalse(self.c.state()['armed']); self.c.ensure_firewall(); self.assertEqual(self.arm.call_count,2)
    async def test_reference_background_connect(self):
        async def fake(*args,**kw):
            if args[0]=='status': return 0,'Connected to Frankfurt in TUN mode, running on deckvpn0'
            return 0,''
        self.cli.side_effect=fake
        with patch.object(guard.Path,'exists',return_value=True):
            await self.c.request({'op':'select','arg':'DE'}); await self.c.request({'op':'connect'}); await self.c.start()
        calls=[x.args for x in self.cli.await_args_list]
        self.assertIn(('site-exclusions','clear'),calls)
        self.assertIn(('config','set-tun-device-name','deckvpn0'),calls)
        self.assertIn(('connect','-y','-4','-l','DE'),calls)
        self.assertEqual(self.c.state()['status'],'connected')
        self.assertEqual(self.c.state()['location'],'Frankfurt')
    async def test_config_error_stops_before_connect(self):
        self.cli.return_value=(7,'bad')
        with self.assertRaises(RuntimeError): await self.c.start()
        self.assertNotIn('connect',[x.args[0] for x in self.cli.await_args_list])
    async def test_connect_failure_visible(self):
        self.cli.return_value=(0,'VPN is disconnected')
        await self.c.start()
        self.assertEqual(self.c.state()['status'],'disconnected')
        self.assertIn('connection not confirmed', self.c.state()['error'])
    async def test_status_not_tied_to_command_process(self):
        self.cli.return_value=(0,'Connected to Germany in TUN mode, running on deckvpn0')
        with patch.object(guard.Path,'exists',return_value=True):
            await self.c.refresh()
        self.assertEqual(self.c.state()['status'],'connected')
        self.assertTrue(self.c.state()['wanted'])
        self.cli.return_value=(0,'VPN is disconnected')
        await self.c.refresh()
        self.assertFalse(self.c.state()['wanted'])
    async def test_injection_and_wrong_type_rejected(self):
        for request in [{'op':'run','arg':'ls'},{'op':'lock','arg':'false'},{'op':'auto','arg':1},{'op':'select','arg':'--boot'}]:
            with self.assertRaises(ValueError): await self.c.request(request)

if __name__=='__main__': unittest.main()
