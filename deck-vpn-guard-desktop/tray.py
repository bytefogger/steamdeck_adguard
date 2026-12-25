"""KDE StatusNotifierItem on the user session bus; no extra process or service."""
import os

ITEM = "org.kde.StatusNotifierItem"
WATCHER = "org.kde.StatusNotifierWatcher"
PATH = "/StatusNotifierItem"
XML = """<node><interface name="org.kde.StatusNotifierItem">
<method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
<property name="Category" type="s" access="read"/>
<property name="Id" type="s" access="read"/>
<property name="Title" type="s" access="read"/>
<property name="Status" type="s" access="read"/>
<property name="WindowId" type="i" access="read"/>
<property name="IconName" type="s" access="read"/>
<property name="IconPixmap" type="a(iiay)" access="read"/>
<property name="OverlayIconName" type="s" access="read"/>
<property name="OverlayIconPixmap" type="a(iiay)" access="read"/>
<property name="AttentionIconName" type="s" access="read"/>
<property name="AttentionIconPixmap" type="a(iiay)" access="read"/>
<property name="AttentionMovieName" type="s" access="read"/>
<property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
<property name="ItemIsMenu" type="b" access="read"/>
<property name="Menu" type="o" access="read"/>
<property name="IconThemePath" type="s" access="read"/>
<signal name="NewIcon"/>
<signal name="NewToolTip"/>
<signal name="NewStatus"><arg type="s"/></signal>
</interface></node>"""

COLORS = {"connected":(91,220,150),"disconnected":(169,182,193),"connecting":(255,195,94),"unknown":(255,195,94),"warning":(255,143,143)}

def presentation(state):
    if not state:
        return "unknown", "Status unavailable · open to authorize"
    status=state.get("status")
    guard="Kill switch on" if state.get("armed") else "Kill switch unverified" if state.get("lock") else "Kill switch off"
    if state.get("lock") and not state.get("armed"):
        kind="warning"
    elif status=="connected":kind="connected"
    elif status=="connecting" or (status=="disconnected" and state.get("wanted")):kind="connecting"
    elif status=="disconnected":kind="disconnected"
    else:kind="unknown"
    title= "Connected" if status=="connected" else "Connecting…" if kind=="connecting" else "Disconnected" if status=="disconnected" else "Status unknown"
    if status=="connected" and state.get("location"):title+=" · "+state["location"]
    return kind, title+"\n"+guard

def icon_bytes(size,kind):
    # ARGB32 pixmap, network byte order. No theme dependency.
    color=COLORS[kind]; data=bytearray()
    for y in range(size):
        for x in range(size):
            nx=(x+.5)/size;ny=(y+.5)/size
            inside=.10<ny<.86 and abs(nx-.5)<(.34 if ny<.55 else max(.02,.34*(.86-ny)/.31))
            top=ny>.1+abs(nx-.5)*.24
            if inside and top:
                check=(.25<nx<.49 and abs(ny-(.48+(nx-.25)*.66))<.055) or (.45<nx<.75 and abs(ny-(.64-(nx-.45)*.94))<.055)
                dash=.30<nx<.70 and abs(ny-.48)<.065
                bang=abs(nx-.5)<.055 and (.26<ny<.51 or .57<ny<.65)
                mark=check if kind=="connected" else dash if kind=="disconnected" else bang
                data.extend((255,17,30,42) if mark else (255,*color))
            else:data.extend((0,0,0,0))
    return bytes(data)

class Tray:
    def __init__(self,root,activate,context,on_unavailable):
        from gi.repository import Gio, GLib
        self.Gio=Gio;self.GLib=GLib;self.root=root;self.activate=activate;self.context=context;self.on_unavailable=on_unavailable
        self.available=False;self.closed=False;self.kind,self.tooltip=presentation(None)
        self.pixmaps=self._pixmaps(self.kind);self.bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        self.node=Gio.DBusNodeInfo.new_for_xml(XML);self.interface=self.node.interfaces[0]
        self.registration=self.bus.register_object(PATH,self.interface,self._method,self._property,None)
        if not self.registration:raise RuntimeError("Could not register tray object")
        self.name=f"org.kde.StatusNotifierItem-{os.getpid()}-1"
        self.owner=Gio.bus_own_name_on_connection(self.bus,self.name,Gio.BusNameOwnerFlags.NONE,self._acquired,self._lost)
        self.watch=0;self.after_id=root.after(50,self._pump)
    def _pixmaps(self,kind):return [(n,n,icon_bytes(n,kind)) for n in (22,32)]
    def _pump(self):
        if self.closed:return
        context=self.GLib.MainContext.default()
        # Bound each tick so D-Bus traffic never starves the GUI.
        for _ in range(25):
            if not context.pending():break
            context.iteration(False)
        self.after_id=self.root.after(50,self._pump)
    def _acquired(self,*_):
        if self.closed:return
        self.watch=self.Gio.bus_watch_name_on_connection(self.bus,WATCHER,self.Gio.BusNameWatcherFlags.NONE,self._appeared,self._vanished)
    def _lost(self,*_):self._vanished()
    def _appeared(self,*_):
        if self.closed:return
        self.bus.call(WATCHER,"/StatusNotifierWatcher",WATCHER,"RegisterStatusNotifierItem",
                      self.GLib.Variant("(s)",(self.name,)),None,self.Gio.DBusCallFlags.NONE,4000,None,self._registered,None)
    def _registered(self,connection,result,_data=None):
        if self.closed:return
        try:connection.call_finish(result);self.available=True
        except Exception:self._vanished()
    def _vanished(self,*_):
        if self.closed:return
        old=self.available;self.available=False
        if old:self.on_unavailable()
    def _method(self,connection,sender,path,iface,method,params,invocation):
        if method in ("Activate","SecondaryActivate"):
            self.root.after_idle(self.activate)
        elif method=="ContextMenu":
            x,y=params.unpack()
            self.root.after_idle(lambda:self.context(x,y))
        invocation.return_value(None)
    def _property(self,connection,sender,path,iface,name):
        values={"Category":("s","SystemServices"),"Id":("s","deck-vpn-guard"),"Title":("s","Deck VPN Guard"),
            "Status":("s","Active"),"WindowId":("i",0),"IconName":("s",""),"IconPixmap":("a(iiay)",self.pixmaps),
            "OverlayIconName":("s",""),"OverlayIconPixmap":("a(iiay)",[]),"AttentionIconName":("s",""),"AttentionIconPixmap":("a(iiay)",[]),
            "AttentionMovieName":("s",""),"ToolTip":("(sa(iiay)ss)",("",self.pixmaps,"Deck VPN Guard",self.tooltip)),
            "ItemIsMenu":("b",False),"Menu":("o","/NO_DBUSMENU"),"IconThemePath":("s","")}
        typ,value=values[name]
        return self.GLib.Variant(typ,value)
    def update(self,state):
        kind,tooltip=presentation(state)
        if (kind,tooltip)==(self.kind,self.tooltip):return
        self.kind,self.tooltip=kind,tooltip;self.pixmaps=self._pixmaps(kind)
        if self.closed:return
        try:
            self.bus.emit_signal(None,PATH,ITEM,"NewIcon",None)
            self.bus.emit_signal(None,PATH,ITEM,"NewToolTip",None)
        except Exception:self._vanished()
    def close(self):
        self.closed=True;self.available=False
        try:self.root.after_cancel(self.after_id)
        except Exception:pass
        if self.watch:self.Gio.bus_unwatch_name(self.watch)
        self.Gio.bus_unown_name(self.owner)
        self.bus.unregister_object(self.registration)
