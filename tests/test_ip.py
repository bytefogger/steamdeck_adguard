import sys, unittest, asyncio
from pathlib import Path
from unittest.mock import patch, AsyncMock, Mock, mock_open
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import main

class ProbeTests(unittest.IsolatedAsyncioTestCase):
    async def test_v4_as_deck_user_no_proxy(self):
        proc=Mock(returncode=0,communicate=AsyncMock(return_value=(b'203.0.113.1',None)))
        with patch.object(main.asyncio,'create_subprocess_exec',new_callable=AsyncMock,return_value=proc) as spawn:
            self.assertEqual(await main.ip_probe(4),'203.0.113.1')
            self.assertEqual(spawn.await_args.args[:6],(main.RUNUSER,'-u','deck','--',main.CURL,'-4'))
            self.assertIn('--noproxy',spawn.await_args.args)
            self.assertNotIn('shell',spawn.await_args.kwargs)
    async def test_invalid_or_wrong_family_not_displayed(self):
        for output in (b'not an ip',b'2001:db8::1'):
            with patch.object(main.asyncio,'create_subprocess_exec',new_callable=AsyncMock,return_value=Mock(returncode=0,communicate=AsyncMock(return_value=(output,None)))):
                self.assertIsNone(await main.ip_probe(4))
    async def test_direct_numeric_probe(self):
        proc=Mock(returncode=0,communicate=AsyncMock(return_value=(b'fl=abc\nip=198.51.100.2\n',None)))
        with patch.object(main.asyncio,'create_subprocess_exec',new_callable=AsyncMock,return_value=proc) as spawn:
            self.assertEqual(await main.ip_probe(4,True),'198.51.100.2')
            self.assertEqual(spawn.await_args.args[-1],'https://1.1.1.1/cdn-cgi/trace')
    async def test_failure_means_unavailable(self):
        with patch.object(main.asyncio,'create_subprocess_exec',new_callable=AsyncMock,return_value=Mock(returncode=7,communicate=AsyncMock(return_value=(b'',None)))):
            self.assertIsNone(await main.ip_probe(4))
    async def test_refuse_vpn_cgroup(self):
        with patch('builtins.open',mock_open(read_data='0::/system.slice/deck-vpn-guard.service')), patch.object(main,'ip_probe',new_callable=AsyncMock) as probe:
            self.assertFalse((await main.check_public_ip())['ok']);probe.assert_not_awaited()
    async def test_check_runs_only_explicitly(self):
        with patch.object(main,'check_public_ip',new_callable=AsyncMock,return_value={'ok':True}) as check:
            self.assertFalse((await main.Plugin().rpc('bad'))['ok']);check.assert_not_awaited()
            self.assertTrue((await main.Plugin().rpc('ip'))['ok']);check.assert_awaited_once()
    async def test_geo_metadata_only_from_fixed_endpoint(self):
        payload=b'{"ip":"203.0.113.1","city_name":"Frankfurt","country_name":"Germany","isp_name":"Example","as_number":64500,"latitude":50.1}'
        proc=Mock(returncode=0,communicate=AsyncMock(return_value=(payload,None)))
        with patch.object(main.asyncio,'create_subprocess_exec',new_callable=AsyncMock,return_value=proc) as spawn:
            self.assertEqual(await main.ip_details(),{'ip':'203.0.113.1','city':'Frankfurt','country':'Germany','isp':'Example','asn':64500})
            self.assertEqual(spawn.await_args.args[:6],(main.RUNUSER,'-u','deck','--',main.CURL,'-4'))
            self.assertEqual(spawn.await_args.args[-1],'https://ipv4.ipleak.net/json/')
            self.assertIn('--max-filesize',spawn.await_args.args)
    async def test_bad_metadata_is_unavailable(self):
        for text in ['[]','bad json','{"ip":"2001:db8::1"}','{"ip":"not ip"}','{"ip":null}']:
            with patch.object(main,'fetch_text',new_callable=AsyncMock,return_value=text):
                self.assertIsNone(await main.ip_details())
    async def test_metadata_failure_does_not_invalidate_other_probes(self):
        with patch('builtins.open',mock_open(read_data='0::/system.slice/plugin_loader.service')), patch.object(main.os,'geteuid',return_value=0), patch.object(main.pwd,'getpwnam',return_value=Mock(pw_uid=1000)), patch.object(main.os.path,'isfile',return_value=True), patch.object(main,'ip_probe',new_callable=AsyncMock,side_effect=['203.0.113.1',None,'203.0.113.1']), patch.object(main,'ip_details',new_callable=AsyncMock,side_effect=RuntimeError()):
            result=await main.check_public_ip()
            self.assertTrue(result['ok'])
            self.assertEqual(result['result']['ipv4'],'203.0.113.1')
            self.assertIsNone(result['result']['details'])
