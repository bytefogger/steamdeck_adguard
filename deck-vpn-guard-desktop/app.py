#!/usr/bin/python3
"""Native desktop controller for Deck VPN Guard."""
import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
import webbrowser
from client import Bridge
from diagnostics import EXTERNAL_URL, run_test, summarize, same_network, addresses
from tray import Tray

BG="#131e2b"; CARD="#1b3444"; FIELD="#203143"; FG="#edf5fb"; MUTED="#b6c8d6"; GOOD="#84e6ae"; WARN="#ffd080"; BAD="#ff9494"; BLUE="#416b8a"
FONT=("DejaVu Sans", 10)
class App:
    def __init__(self, root, bridge=None):
        self.root=root; self.bridge=bridge or Bridge()
        self.state=None; self.baseline=None; self.last_test_state=None; self.busy=False; self.closed=False
        self.queue=queue.Queue(); self.dialog=None; self.tray=None
        root.title("Deck VPN Guard"); root.geometry("480x720"); root.minsize(420,620); root.configure(bg=BG);root.protocol("WM_DELETE_WINDOW",self.hide_or_close)
        style=ttk.Style(root);style.theme_use("clam")
        style.configure("TCheckbutton",background=FIELD,foreground=FG,font=FONT,indicatorbackground="#40586b")
        style.map("TCheckbutton",background=[("active",FIELD)],foreground=[("disabled",MUTED),("active",FG)])
        outer=tk.Frame(root,bg=BG);outer.pack(fill="both",expand=True,padx=16,pady=14)
        heading=tk.Frame(outer,bg=BG);heading.pack(fill="x",pady=(0,8))
        self.label(heading,"DECK VPN GUARD",size=12,bold=True,color=MUTED).pack(side="left")
        tk.Button(heading,text="Quit",command=self.close,bg=BG,fg=MUTED,activebackground=FIELD,activeforeground=FG,relief="flat",bd=0).pack(side="right")
        tk.Button(heading,text="Hide",command=self.hide_or_close,bg=BG,fg=MUTED,activebackground=FIELD,activeforeground=FG,relief="flat",bd=0).pack(side="right")
        hero=tk.Frame(outer,bg=CARD,highlightthickness=1,highlightbackground="#355163");hero.pack(fill="x")
        top=tk.Frame(hero,bg=CARD);top.pack(fill="x",padx=14,pady=(14,4))
        self.shield=tk.Canvas(top,width=42,height=46,bg=CARD,highlightthickness=0);self.shield.pack(side="left",padx=(0,10))
        self.shield.create_polygon(21,3,38,10,37,25,31,34,21,42,11,34,5,25,4,10,outline=MUTED,fill="",width=2,tags="shield")
        self.shield.create_line(12,21,19,28,30,15,fill=MUTED,width=2,tags="check")
        info=tk.Frame(top,bg=CARD);info.pack(side="left",fill="x",expand=True)
        self.title=self.label(info,"Locked",size=23,bold=True,color=WARN,bg=CARD);self.title.pack(anchor="w")
        self.subtitle=self.label(info,"Authorize desktop controls",bg=CARD,color=MUTED);self.subtitle.pack(anchor="w")
        badges=tk.Frame(hero,bg=CARD);badges.pack(fill="x",padx=14,pady=(5,14))
        self.guard_badge=self.label(badges,"Kill switch unknown",bg="#142634",color=MUTED,size=9,bold=True);self.guard_badge.pack(side="left",ipadx=6,ipady=4,padx=(0,6))
        self.auto_badge=self.label(badges,"Auto-connect unknown",bg="#142634",color=MUTED,size=9,bold=True);self.auto_badge.pack(side="left",ipadx=6,ipady=4)
        self.connect=self.button(outer,"Unlock controls",self.unlock,BLUE);self.connect.pack(fill="x",pady=(9,4))
        self.server_label=self.label(outer,"Location: Fastest available",color=MUTED);self.server_label.pack(anchor="w",pady=(7,2))
        self.server=self.button(outer,"Select server…",self.locations);self.server.pack(fill="x",pady=(0,8))
        self.section(outer,"PROTECTION")
        protect=tk.Frame(outer,bg=FIELD);protect.pack(fill="x",pady=(0,8))
        self.auto_value=tk.BooleanVar(value=False)
        self.auto=ttk.Checkbutton(protect,text="Connect at boot",variable=self.auto_value,command=self.change_auto);self.auto.pack(anchor="w",padx=10,pady=(8,5))
        self.guard=self.button(protect,"Enable kill switch",self.change_guard);self.guard.pack(fill="x",padx=8,pady=(0,8))
        self.section(outer,"NETWORK CHECK")
        actions=tk.Frame(outer,bg=BG);actions.pack(fill="x")
        self.test=self.button(actions,"Run network test",self.network_test,BLUE);self.test.pack(side="left",fill="x",expand=True,padx=(0,4))
        self.external=self.button(actions,"IP / DNS leak test ↗",lambda:webbrowser.open(EXTERNAL_URL));self.external.pack(side="left",fill="x",expand=True,padx=(4,0))
        result=tk.Frame(outer,bg=FIELD);result.pack(fill="both",expand=True,pady=(8,4))
        self.summary=self.label(result,"No test yet",bg=FIELD,color=MUTED,bold=True,wrap=390);self.summary.pack(anchor="w",fill="x",padx=10,pady=(9,4))
        self.details=self.label(result,"Exit country · provider · ASN",bg=FIELD,color=MUTED,wrap=390);self.details.pack(anchor="w",fill="x",padx=10)
        self.ips=self.label(result,"IPv4  —\nIPv6  —\nDirect IPv4  —",bg=FIELD,color=FG,wrap=390);self.ips.pack(anchor="w",fill="x",padx=10,pady=4)
        self.footer=self.label(outer,"Tests contact ipify, Cloudflare and IPLeak on demand.",color=MUTED,size=9,wrap=420);self.footer.pack(anchor="w")
        try:self.tray=Tray(root,self.toggle_window,self.tray_context,self.show_window)
        except Exception:self.tray=None
        self.update_ui();root.after(100,self.deliver);root.after(350,self.unlock);root.after(2500,self.poll)

    def label(self,parent,text,size=10,bold=False,color=FG,bg=BG,wrap=None):
        return tk.Label(parent,text=text,font=(FONT[0],size,"bold" if bold else "normal"),fg=color,bg=bg,anchor="w",justify="left",wraplength=wrap or 0)
    def section(self,parent,text):
        self.label(parent,text,size=10,bold=True,color=MUTED).pack(anchor="w",pady=(4,4))
    def button(self,parent,text,command,color=FIELD):
        return tk.Button(parent,text=text,command=command,font=(FONT[0],10,"bold"),bg=color,fg=FG,activebackground="#4a718c",activeforeground=FG,
                         disabledforeground="#71889b",relief="flat",bd=0,padx=10,pady=8,highlightthickness=1,highlightbackground=color,cursor="hand2")
    def submit(self,name,fn,done=None,clear=False):
        if self.busy or self.closed:return
        self.busy=True; self.footer.config(text=name,fg=WARN)
        if clear:self.clear_result()
        self.update_ui()
        def work():
            try:self.queue.put((True,fn(),done))
            except Exception as exc:self.queue.put((False,str(exc),None))
        threading.Thread(target=work,daemon=True).start()
    def deliver(self):
        if self.closed:return
        try:
            while True:
                ok,value,done=self.queue.get_nowait();self.busy=False
                if ok:
                    self.footer.config(text="Tests contact ipify, Cloudflare and IPLeak on demand.",fg=MUTED)
                    if done:done(value)
                else:
                    self.footer.config(text=value[:200],fg=BAD)
                    self.state=None; self.last_test_state=None; self.summary.config(text="Connection status unavailable; recheck network.",fg=WARN)
                self.update_ui()
        except queue.Empty:pass
        self.root.after(100,self.deliver)
    def unlock(self):
        if self.busy or self.bridge.alive:return
        def start():self.bridge.open();return self.bridge.call("state")
        self.submit("Waiting for authorization…",start,self.store_state)
    def store_state(self,value):
        if self.last_test_state and not same_network(self.last_test_state,value):
            self.summary.config(text="Network changed; run a new test.",fg=WARN)
            self.last_test_state=None
        self.state=value
    def poll(self):
        if self.closed:return
        if self.bridge.alive and not self.busy and self.dialog is None:
            # Periodic polling is local only. Do not replace meaningful footer messages.
            self.busy=True
            def work():
                try:self.queue.put((True,self.bridge.call("state"),self.store_state))
                except Exception as exc:self.queue.put((False,str(exc),None))
            threading.Thread(target=work,daemon=True).start()
        self.root.after(2500,self.poll)
    def update_ui(self):
        s=self.state
        if not s:
            title,color,detail=("Locked",WARN,"Authorize desktop controls") if not self.bridge.alive else ("Unavailable",WARN,"VPN service not responding")
        else:
            status=s.get("status");wanted=s.get("wanted")
            title,color,detail=("Connected",GOOD,s.get("location") or "VPN tunnel active") if status=="connected" else (
                ("Connecting…",WARN,"Waiting for tunnel") if status=="connecting" or (status=="disconnected" and wanted) else
                ("Disconnected",MUTED,"Kill switch rules active" if s.get("armed") else "VPN tunnel inactive") if status=="disconnected" else ("Status unknown",WARN,"Connection not confirmed"))
        self.title.config(text=title,fg=color);self.subtitle.config(text=detail)
        self.shield.itemconfigure("shield",outline=color);self.shield.itemconfigure("check",fill=color if title=="Connected" else CARD)
        self.guard_badge.config(text=("Kill switch unknown" if not s else "Kill switch on" if s.get("armed") else "Guard unverified" if s.get("lock") else "Kill switch off"),fg=(GOOD if s and s.get("armed") else BAD if s and s.get("lock") else MUTED))
        self.auto_badge.config(text=("Auto-connect unknown" if not s else "Auto-connect on" if s.get("auto") else "Auto-connect off"),fg=GOOD if s and s.get("auto") else MUTED)
        label="Unlock controls" if not self.bridge.alive else "Refresh connection" if not s else "Disconnect" if s.get("status")=="connected" else "Cancel connection" if s.get("wanted") or s.get("status")=="connecting" else "Connect"
        self.connect.config(text=label,command=self.toggle_connection,state="disabled" if self.busy else "normal")
        enabled="normal" if s and not self.busy else "disabled"
        for widget in (self.server,self.guard,self.test):widget.config(state=enabled)
        self.auto.config(state=enabled)
        self.auto_value.set(bool(s and s.get("auto")))
        self.guard.config(text="Turn off kill switch…" if s and (s.get("armed") or s.get("lock")) else "Enable kill switch")
        self.server_label.config(text="Location: "+(s.get("selected") or "Fastest available" if s else "—"))
        if s and s.get("error"):self.subtitle.config(text=s["error"][:120])
        if self.tray:self.tray.update(s)
    def command(self,op,arg=None,label="Working…"):
        self.submit(label,lambda:self.bridge.call(op,arg),self.store_state,clear=True)
    def toggle_connection(self):
        if not self.bridge.alive:self.unlock();return
        if self.state is None:self.submit("Checking service…",lambda:self.bridge.call("state"),self.store_state);return
        disconnect=self.state.get("wanted") or self.state.get("status") in ("connected","connecting")
        self.command("disconnect" if disconnect else "connect",label="Disconnecting…" if disconnect else "Connecting…")
    def change_auto(self):self.command("auto",bool(self.auto_value.get()),label="Saving setting…")
    def change_guard(self):
        active=self.state and (self.state.get("armed") or self.state.get("lock"))
        if active and not messagebox.askyesno("Turn off kill switch","Disabling allows ordinary internet traffic outside the VPN.",parent=self.root):return
        self.command("lock",not bool(active),label="Updating kill switch…")
    def locations(self):
        self.submit("Loading servers…",lambda:self.bridge.call("locations"),self.show_locations)
    def show_locations(self,result):
        items=[{"location":"","label":"Fastest available"}]+result.get("locations",[])
        popup=tk.Toplevel(self.root);self.dialog=popup;popup.title("Select server");popup.configure(bg=BG);popup.geometry("430x520");popup.transient(self.root);popup.grab_set()
        def close():
            self.dialog=None;popup.destroy()
        popup.protocol("WM_DELETE_WINDOW",close)
        search=tk.StringVar()
        entry=tk.Entry(popup,textvariable=search,bg=FIELD,fg=FG,insertbackground=FG,font=FONT,relief="flat");entry.pack(fill="x",padx=12,pady=10,ipady=7)
        frame=tk.Frame(popup,bg=BG);frame.pack(fill="both",expand=True,padx=12)
        sc=tk.Scrollbar(frame);sc.pack(side="right",fill="y")
        box=tk.Listbox(frame,bg=FIELD,fg=FG,selectbackground=BLUE,font=FONT,bd=0,highlightthickness=0,yscrollcommand=sc.set);box.pack(fill="both",expand=True);sc.config(command=box.yview)
        visible=[]
        def update(*_):
            nonlocal visible
            visible=[x for x in items if search.get().casefold() in x["label"].casefold()]
            box.delete(0,"end")
            for x in visible:box.insert("end",x["label"])
            if visible:box.selection_set(0)
        def select(*_):
            if box.curselection():
                value=visible[box.curselection()[0]]["location"];close();self.command("select",value,"Changing server…")
        search.trace_add("write",update);update();entry.focus_set();box.bind("<Double-Button-1>",select);box.bind("<Return>",select);popup.bind("<Escape>",lambda _:close())
        self.button(popup,"Select",select,BLUE).pack(fill="x",padx=12,pady=10)
    def clear_result(self):
        self.last_test_state=None
        self.summary.config(text="Run a new network test.",fg=MUTED);self.details.config(text="Exit country · provider · ASN");self.ips.config(text="IPv4  —\nIPv6  —\nDirect IPv4  —")
    def network_test(self):
        def work():
            before=self.bridge.call("state");result=run_test();after=self.bridge.call("state");return before,result,after
        self.submit("Testing IPv4, IPv6 and exit details…",work,self.show_result,clear=True)
    def show_result(self,data):
        before,result,after=data;self.state=after;self.last_test_state=after if same_network(before,after) else None
        text,tone=summarize(result,before,after,self.baseline)
        if same_network(before,after) and before.get("status")=="disconnected" and not any(before.get(k) for k in ("wanted","lock","armed")) and addresses(result):self.baseline=result
        self.summary.config(text=text,fg={"good":GOOD,"bad":BAD,"warn":WARN,"info":MUTED}[tone])
        d=result.get("details") or {}
        place=", ".join(v for v in (d.get("city"),d.get("country")) if v)
        provider=" · ".join(v for v in (d.get("isp"),f"AS{d['asn']}" if d.get("asn") else "") if v)
        self.details.config(text="\n".join(v for v in (place,provider, f"Exit {d['ip']}" if d.get("ip") else "") if v) or "Exit details unavailable")
        self.ips.config(text="\n".join(f"{label}  {result.get(key) or 'Blocked / unavailable'}" for label,key in (("IPv4","ipv4"),("IPv6","ipv6"),("Direct IPv4","direct")))+f"\nTest: {result.get('elapsed',0):.1f} s")
    def show_window(self):
        if self.closed:return
        self.root.deiconify();self.root.lift();self.root.focus_force()
    def toggle_window(self):
        if self.root.state()=="withdrawn":self.show_window()
        else:self.hide_or_close()
    def hide_or_close(self):
        if self.tray and self.tray.available and self.dialog is None:
            self.root.withdraw()
        elif self.dialog is None:self.close()
    def tray_context(self,x,y):
        self.show_window()
        menu=tk.Menu(self.root,tearoff=0)
        menu.add_command(label="Open Deck VPN Guard",command=self.show_window)
        menu.add_command(label="Hide to tray",command=self.hide_or_close)
        menu.add_separator();menu.add_command(label="Quit app (keep VPN)",command=self.close)
        try:menu.tk_popup(x,y)
        finally:menu.grab_release()
    def close(self):
        self.closed=True
        if self.tray:self.tray.close()
        self.bridge.close();self.root.destroy()

def main():
    if os.geteuid()==0:raise SystemExit("Run the desktop app as your normal user, not root.")
    root=tk.Tk();App(root);root.mainloop()
if __name__=="__main__":main()
