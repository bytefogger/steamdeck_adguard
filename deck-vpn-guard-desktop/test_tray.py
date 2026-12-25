import unittest
from unittest.mock import Mock
from tray import Tray, presentation, icon_bytes, XML

class TestTray(unittest.TestCase):
    def test_icon_status_and_size(self):
        for kind in ("connected","disconnected","connecting","unknown","warning"):
            self.assertEqual(len(icon_bytes(22,kind)),22*22*4)
        self.assertNotEqual(icon_bytes(22,"connected"),icon_bytes(22,"disconnected"))
    def test_unavailable_never_green(self):
        self.assertEqual(presentation(None)[0],"unknown")
        self.assertNotEqual(presentation({"status":"connected","lock":True,"armed":False})[0],"connected")
    def test_state_tooltip(self):
        kind,text=presentation({"status":"connected","location":"Amsterdam","armed":True})
        self.assertEqual(kind,"connected")
        self.assertIn("Amsterdam",text);self.assertIn("Kill switch on",text)
    def test_state_change_signals(self):
        tray=object.__new__(Tray);tray.kind,tray.tooltip=presentation(None);tray.pixmaps=tray._pixmaps(tray.kind)
        tray.closed=False;tray.bus=Mock();tray.update({"status":"connected","armed":True})
        self.assertEqual(tray.bus.emit_signal.call_count,2)
        tray.update({"status":"connected","armed":True})
        self.assertEqual(tray.bus.emit_signal.call_count,2)
    def test_watcher_loss_restores_window(self):
        tray=object.__new__(Tray);tray.closed=False;tray.available=True;tray.on_unavailable=Mock()
        tray._vanished();self.assertFalse(tray.available);tray.on_unavailable.assert_called_once()
    def test_gio_property_types(self):
        try:from gi.repository import Gio,GLib
        except ImportError:self.skipTest("Gio not installed")
        node=Gio.DBusNodeInfo.new_for_xml(XML)
        tray=object.__new__(Tray);tray.GLib=GLib;tray.kind,tray.tooltip=presentation(None);tray.pixmaps=tray._pixmaps(tray.kind)
        for prop in node.interfaces[0].properties:
            self.assertEqual(tray._property(None,None,None,None,prop.name).get_type_string(),prop.signature)
