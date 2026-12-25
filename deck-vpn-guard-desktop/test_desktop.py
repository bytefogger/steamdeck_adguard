import io
import json
import os
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock
import bridge
import diagnostics

class BridgeTests(unittest.TestCase):
    def test_allowed(self):
        for op,arg in [('state',None),('locations',None),('connect',None),('disconnect',None),('select','Berlin'),('auto',False),('lock',True)]:
            self.assertEqual(bridge.validate({'op':op,'arg':arg}),{'op':op,'arg':arg})
    def test_reject_arbitrary_and_malformed(self):
        for value in ([], {'op':'exec','arg':'id'}, {'op':'auto','arg':'yes'}, {'op':'select','arg':'--help'},
                      {'op':'select','arg':'x\ny'}, {'op':'state','arg':'bad'}, {'op':'state','cmd':'id'}):
            with self.assertRaises(ValueError):bridge.validate(value)
    def test_bridge_protocol(self):
        source=io.StringIO('{"op":"state"}\n{"op":"connect"}\n')
        output=io.StringIO()
        bridge.serve(source,output,lambda req:{"ok":True,"result":bridge.validate(req)})
        lines=[json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(lines[0],{"ready":True})
        self.assertEqual(lines[1]["result"]["op"],"state")
        self.assertEqual(lines[2]["result"]["op"],"connect")
    def test_bounded_request(self):
        output=io.StringIO();bridge.serve(io.StringIO("x"*5000+"\n"),output)
        self.assertEqual(output.getvalue(),'{"ready":true}\n')
    def test_unix_socket_forwarding(self):
        mocked=Mock()
        sock=Mock();sock.__enter__=Mock(return_value=sock);sock.__exit__=Mock(return_value=False)
        stream=io.BytesIO(b'{"ok":true,"result":{"status":"connected"}}\n')
        sock.makefile.return_value=stream
        with patch.object(bridge.socket,'socket',return_value=sock):
            self.assertEqual(bridge.rpc({'op':'state'})['result']['status'],'connected')
            sock.connect.assert_called_once_with(bridge.SOCKET)
            self.assertEqual(json.loads(sock.sendall.call_args.args[0]),{'op':'state','arg':None})

class DiagnosticsTests(unittest.TestCase):
    def test_details(self):
        self.assertEqual(diagnostics.parse_details('{"ip":"203.0.113.1","city_name":"Berlin","country_name":"Germany","isp_name":"Example","as_number":64500}'),
                         {"ip":"203.0.113.1","city":"Berlin","country":"Germany","isp":"Example","asn":64500})
        self.assertIsNone(diagnostics.parse_details('{"ip":"2001:db8::1"}'))
    def test_numeric_probe(self):
        with patch.object(diagnostics.subprocess,"run",return_value=Mock(returncode=0,stdout=b'ip=203.0.113.2\n')) as run:
            self.assertEqual(diagnostics.probe("direct"),"203.0.113.2")
            self.assertIn("--noproxy",run.call_args.args[0])
            self.assertEqual(run.call_args.args[0][-1],"https://1.1.1.1/cdn-cgi/trace")
    def test_compare_baseline(self):
        state={"status":"connected","wanted":True,"armed":True}
        original={"ipv4":"203.0.113.1"}
        self.assertEqual(diagnostics.summarize({"ipv4":"203.0.113.1"},state,state,original)[1],"bad")
        self.assertEqual(diagnostics.summarize({"ipv4":"198.51.100.1"},state,state,original)[1],"good")
    def test_guard_detects_fourth_probe(self):
        state={"status":"disconnected","wanted":False,"armed":True}
        self.assertEqual(diagnostics.summarize({"details":{"ip":"203.0.113.1"}},state,state)[1],"bad")
        self.assertEqual(diagnostics.summarize({},state,state)[1],"good")
    def test_network_change(self):
        self.assertEqual(diagnostics.summarize({},{"status":"disconnected"},{"status":"connected"})[1],"warn")
    def test_root_diagnostics_refused(self):
        with patch.object(diagnostics.os,"geteuid",return_value=0):
            with self.assertRaises(RuntimeError):diagnostics.run_test()
