#!/usr/bin/python3
"""SendSpan 1.9 — unified, adaptive Libadwaita desktop application."""
from sendspan_meta import APP_ID, VERSION
from sendspan_i18n import tr, set_language, language_setting
import argparse
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import threading
import gi
gi.require_version('Gtk','4.0')
gi.require_version('Adw','1')
gi.require_version('GdkPixbuf','2.0')
from gi.repository import Adw, Gtk, Gdk, Gio, GLib, GObject, Pango, GdkPixbuf
from devices import discover
from dashboard import preferred, save_favorite, FAVORITE, SAMSUNG, collect_paths, diagnostic
from history import entries, clear
from panel import inspect_status
from receive_actions import destination, local_file, can_open, act
from share_text import share, read_text, encode_text, MAX_BYTES
from ui_logic import history_path_signature, sizefmt, file_icon, filter_rows, summary, datefmt, thumbnail_key, thumbnail_png, ProgressMailbox, load_previews, save_previews, peer_totals, preview_allowed, device_icon, android_choices, read_target, configure_target, SHORTCUTS
from transfer import run_transfer

BASE=Path(__file__).parent
HISTORY_PAGES = ('home', 'receive', 'history')
CSS=b'''
.ts-hero { background: linear-gradient(125deg, #163d68, #24558a 55%, #18756e); color: #ffffff; border-radius: 20px; padding: 20px; }
.ts-hero label { color: #ffffff; }
.ts-hero .ts-muted { color: #d3e6f4; }
.ts-brand { font-size: 19px; font-weight: 700; }
.ts-display { font-size: 29px; font-weight: 700; }
.ts-kicker { font-size: 12px; font-weight: 600; }
.ts-section { font-size: 16px; font-weight: 700; }
.ts-stat { font-size: 23px; font-weight: 700; }
.ts-tile { padding: 14px; border-radius: 14px; }
.ts-transfer { padding: 10px 12px; }
.ts-status { font-weight: 600; }
.ts-sidebar .dim-label, .ts-main .dim-label { opacity: 0.85; }
.ts-glyph { padding: 10px; border-radius: 12px; background: alpha(@accent_color, 0.13); color: @accent_color; }
.ts-drop { border: 2px dashed alpha(@accent_color,0.42); border-radius: 18px; padding: 24px; background: alpha(@accent_color,0.055); }
.ts-drop.drag-active { background: alpha(@accent_color,0.18); border-color: @accent_color; }
.ts-good { color: @success_color; }
.ts-warn { color: @warning_color; }
.ts-bad { color: @error_color; }
.ts-pill { border-radius: 99px; padding: 4px 10px; background: alpha(currentColor,0.10); font-size: 11px; font-weight: 700; }
.ts-sidebar { padding: 10px; }
.ts-nav { background: transparent; }
.ts-nav row { padding: 6px 10px; border-radius: 9px; margin-bottom: 2px; }
.ts-editor { border-radius: 12px; border: 1px solid alpha(currentColor,0.14); background: @view_bg_color; }
.ts-editor textview, .ts-editor textview text { background: transparent; }
.ts-transfer-strip { padding: 12px 20px; }
.ts-preview { border-radius: 9px; background: alpha(@accent_color,0.10); }
.ts-device { border-radius: 13px; padding: 11px 12px; border: 1px solid alpha(currentColor,0.11); background: alpha(currentColor,0.035); }
.ts-device:hover { background: alpha(@accent_color,0.08); }
.ts-device.ts-selected { border-color: @accent_color; background: alpha(@accent_color,0.12); }
.ts-device-name { font-weight: 700; }
.ts-compact { padding: 5px 10px; }
.ts-compact .ts-glyph { padding: 5px; border-radius: 8px; }

'''

PAGES=[('home',tr('Accueil'),'go-home-symbolic'),('send',tr('Envoyer'),'document-send-symbolic'),('receive',tr('Réception'),'folder-download-symbolic'),('text',tr('Texte et liens'),'edit-paste-symbolic'),('history',tr('Historique'),'document-open-recent-symbolic'),('settings',tr('Préférences'),'emblem-system-symbolic')]

def box(vertical=False, spacing=8, **kw):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,spacing=spacing,**kw)
def margins(w,n):
    for s in ('top','bottom','start','end'): getattr(w,'set_margin_'+s)(n)
    return w
def label(text='', css=None, wrap=False, **kw):
    w=Gtk.Label(label=text,xalign=0,wrap=wrap,**kw)
    if css: w.add_css_class(css)
    return w
def icon(name,size=20,css=None):
    w=Gtk.Image.new_from_icon_name(name); w.set_pixel_size(size)
    if css: w.add_css_class(css)
    w.set_valign(Gtk.Align.CENTER); w.set_halign(Gtk.Align.CENTER)
    return w
def set_accessible_label(widget, text):
    widget.update_property([Gtk.AccessibleProperty.LABEL], [text])

def button(text, fn, css=None, symbol=None):
    b=Gtk.Button()
    if symbol:
        content=box(spacing=7); content.append(icon(symbol,16)); content.append(Gtk.Label(label=text)); b.set_child(content)
        set_accessible_label(b, text)
    else: b.set_label(text)
    if css: b.add_css_class(css)
    b.connect('clicked',lambda *_:fn()); return b
def icon_button(name,tip,fn):
    b = Gtk.Button(icon_name=name, tooltip_text=tip)
    set_accessible_label(b, tip)
    b.add_css_class('flat')
    b.connect('clicked', lambda *_: fn())
    return b
def empty(parent):
    while (c:=parent.get_first_child()) is not None: parent.remove(c)
def card(vertical=True,spacing=10):
    b=box(vertical,spacing); b.add_css_class('card'); b.add_css_class('ts-tile'); return b
def section(parent,title,desc=None):
    parent.append(label(title,'ts-section'))
    if desc: parent.append(label(desc,'dim-label',True))
def state_label(text,kind=''):
    w=label(text,'ts-pill'); w.set_halign(Gtk.Align.START)
    if kind: w.add_css_class('ts-'+kind)
    return w

def spawn(name,*args):
    return subprocess.Popen(['/usr/bin/python3',str(BASE/name),*args],start_new_session=True)

class Window(Adw.ApplicationWindow):
    def __init__(self, app, page='home', paste=False, open_path=None):
        super().__init__(application=app,title='SendSpan',default_width=1040,default_height=740)
        self.set_size_request(440,460)
        self.closed=False; self.loading=False; self.devices=[]; self.rows=[]; self.paths=[]; self.text_cancel=None; self.text_revision=0; self.fav=''; self.text_busy=False; self.history_loading=False; self.diagnosing=False; self.status={}; self.last_error=''; self.drop_dir=None
        self.file_busy=False; self.file_cancel=None; self.mailbox=ProgressMailbox(); self.file_fraction=None; self.history_signature=None
        self.history_paths = None
        self.history_force_pending = False
        self.history_forcing = False
        self.history_dirty = set(HISTORY_PAGES)
        self.history_timer = None
        self.preview_pool=ThreadPoolExecutor(max_workers=2,thread_name_prefix='tailshare-preview'); self.preview_cache=OrderedDict(); self.preview_pending={}; self.preview_file=FAVORITE.parent/'previews'; self.previews_enabled=load_previews(self.preview_file); self.preview_generation=threading.Event()
        self.outgoing_file=FAVORITE.parent/'previews-outgoing'; self.outgoing_previews=load_previews(self.outgoing_file,False); self.density_file=FAVORITE.parent/'compact-history'; self.compact_history=load_previews(self.density_file,False); self.send_ip=''; self.device_buttons={}; self.device_signature=None
        self.auto_history_file=FAVORITE.parent/'auto-history'; self.auto_history=load_previews(self.auto_history_file); self.setup_busy=False; self.setup_devices=[]
        self.connect('close-request',self.on_close)
        self.overlay=Adw.ToastOverlay(); self.set_content(self.overlay)
        self.split=Adw.OverlaySplitView(); self.split.set_min_sidebar_width(190); self.split.set_max_sidebar_width(218); self.split.set_sidebar_width_fraction(.21); self.overlay.set_child(self.split)
        sidebar=Adw.ToolbarView(); self.split.set_sidebar(sidebar)
        sidebar_head=Adw.HeaderBar(); sidebar_head.set_show_end_title_buttons(False); sidebar_head.set_title_widget(label('SendSpan','ts-brand')); sidebar.add_top_bar(sidebar_head)
        navbody=box(True,10); navbody.add_css_class('ts-sidebar'); sidebar.set_content(navbody)
        mark=box(spacing=10); mark.append(self.brand_icon()); tag=box(True,3); tag.append(label(tr('Espace personnel'),'heading',True)); tag.append(label(tr('Tes appareils, reliés.'),'dim-label',True)); mark.append(tag); navbody.append(mark)
        self.nav=Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE); self.nav.add_css_class('ts-nav'); self.nav.add_css_class('navigation-sidebar'); navbody.append(self.nav); self.navrows={}
        for name,title,symbol in PAGES:
            r=Gtk.ListBoxRow(); content=box(spacing=12); content.append(icon(symbol,19)); content.append(label(title)); r.set_child(content); self.nav.append(r); self.navrows[name]=r
        # Connect once all pages have been built.
        filler=box(); filler.set_vexpand(True); navbody.append(filler)
        self.sidebar_state=label(tr('Connexion en cours…'),'dim-label',True); self.sidebar_indicator=icon('network-offline-symbolic',16); state=box(spacing=7); state.append(self.sidebar_indicator); state.append(self.sidebar_state); navbody.append(state); navbody.append(label(f'SendSpan  ·  {VERSION}','caption'))
        toolbar=Adw.ToolbarView(); toolbar.add_css_class('ts-main'); self.split.set_content(toolbar)
        head=Adw.HeaderBar(); toolbar.add_top_bar(head)
        menu_label = tr('Afficher la navigation')
        self.menu_toggle = Gtk.ToggleButton(icon_name='sidebar-show-symbolic', tooltip_text=menu_label)
        set_accessible_label(self.menu_toggle, menu_label)
        head.pack_start(self.menu_toggle)
        self.split.bind_property('show-sidebar',self.menu_toggle,'active',GObject.BindingFlags.BIDIRECTIONAL|GObject.BindingFlags.SYNC_CREATE)
        self.title_widget=Adw.WindowTitle(title=tr('Accueil'),subtitle='SendSpan'); head.set_title_widget(self.title_widget)
        self.refresh_button=icon_button('view-refresh-symbolic',tr('Actualiser les appareils et l’historique'),self.refresh_all); head.pack_end(self.refresh_button)
        self.stack=Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,transition_duration=160); self.stack.set_vexpand(True); content=box(True,0); content.append(self.stack); toolbar.set_content(content); self.build_transfer_strip(content)
        try:
            bp=Adw.Breakpoint.new(Adw.BreakpointCondition.parse('max-width: 760sp'))
            yes=GObject.Value(GObject.TYPE_BOOLEAN,True); no=GObject.Value(GObject.TYPE_BOOLEAN,False)
            bp.add_setter(self.split,'collapsed',yes); bp.add_setter(self.split,'show-sidebar',no); self.add_breakpoint(bp)
        except (TypeError,AttributeError,ValueError,GLib.Error):
            # Sidebar remains manually collapsible on older GI bindings.
            pass
        self.build_home(); self.build_send(); self.build_receive(); self.build_text(); self.build_history(); self.build_settings()
        self.nav.connect('row-selected',self.on_nav); self.install_shortcuts(app); self.navigate('settings' if page=='home' and not read_target(SAMSUNG) else page, refresh=False); self.refresh_all()
        if open_path: self.load_text(open_path)
        if paste:
            def active(w,*_):
                if w.is_active():
                    w.disconnect(handler); self.paste_text()
            handler=self.connect('notify::is-active',active)
            if self.is_active(): self.disconnect(handler); self.paste_text()
        self.connect('notify::is-active',self.history_activity_changed)
    def install_shortcuts(self,app):
        for name,_,accel,_ in SHORTCUTS:
            action=Gio.SimpleAction.new(name,None)
            if name=='refresh': callback=self.refresh_all
            elif name=='paste': callback=lambda:(self.navigate('text'),self.paste_text())
            else: callback=lambda name=name:self.navigate(name)
            action.connect('activate',lambda _a,_p,fn=callback:fn()); self.add_action(action)
            app.set_accels_for_action('win.'+name,[accel])
    def brand_icon(self):
        data=Path(os.environ.get('XDG_DATA_HOME',str(Path.home()/'.local/share')))
        candidates=(BASE.parent/'assets/sendspan.svg', data/f'icons/hicolor/scalable/apps/{APP_ID}.svg', Path('/usr/share/sendspan/assets/sendspan.svg'), Path(f'/usr/share/icons/hicolor/scalable/apps/{APP_ID}.svg'))
        for asset in candidates:
            if not asset.is_file(): continue
            try:
                pixbuf=GdkPixbuf.Pixbuf.new_from_file_at_scale(str(asset),48,48,True)
                picture=Gtk.Picture.new_for_paintable(Gdk.Texture.new_for_pixbuf(pixbuf)); picture.set_content_fit(Gtk.ContentFit.CONTAIN)
                picture.set_can_shrink(False); picture.set_size_request(48,48); picture.set_valign(Gtk.Align.CENTER); picture.set_halign(Gtk.Align.CENTER)
                return picture
            except GLib.Error: continue
        return icon(APP_ID,48)
    def on_close(self,*_):
        if self.text_busy or self.file_busy or self.setup_busy:
            self.toast(tr('Termine ou annule le transfert avant de fermer.')); return True
        self.closed=True
        self.update_history_timer()
        self.preview_generation.set()
        self.preview_pool.shutdown(wait=False,cancel_futures=True)
        return False
    def toast(self,text):
        if not self.closed: self.overlay.add_toast(Adw.Toast.new(str(text)[:240]))
    def job(self,work,done):
        def finish(result,error):
            if not self.closed: done(result,error)
            return False
        def run():
            try: result,error=work(),None
            except Exception as e: result,error=None,str(e)
            GLib.idle_add(finish,result,error)
        threading.Thread(target=run,daemon=True).start()
    def page(self,name):
        scroll=Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER); clamp=Adw.Clamp(maximum_size=860,tightening_threshold=620); scroll.set_child(clamp)
        root=margins(box(True,14),22); clamp.set_child(root); self.stack.add_named(scroll,name); return root
    def heading(self,root,title,desc):
        h=box(True,4); h.append(label(title,'ts-display',True)); h.append(label(desc,'dim-label',True)); root.append(h)
    def on_nav(self,_list,row):
        if row is None: return
        name=next((k for k,v in self.navrows.items() if v==row),None)
        if name and name != self.stack.get_visible_child_name(): self.navigate(name)
    def navigate(self,name,refresh=True):
        if name not in self.navrows: name='home'
        self.stack.set_visible_child_name(name); self.title_widget.set_title(next(t for k,t,_ in PAGES if k==name))
        if self.nav.get_selected_row()!=self.navrows[name]: self.nav.select_row(self.navrows[name])
        if self.split.get_collapsed(): self.split.set_show_sidebar(False)
        if name in HISTORY_PAGES:
            if self.history_signature is not None:
                self.render_visible_history()
            if refresh:
                self.refresh_history()
    def build_home(self):
        root=self.page('home')
        hero=box(True,12); hero.add_css_class('ts-hero'); root.append(hero)
        hero.append(label(tr('Partage privé · Taildrop'),'ts-kicker')); hero.append(label(tr('Tout à portée de main.'),'ts-display',True)); hero.append(label(tr('Tes fichiers, tes idées, tes appareils. Sans perdre un octet.'),'ts-muted',True))
        actions=box(spacing=8); actions.append(button(tr('Envoyer des fichiers'),lambda:self.navigate('send'),'suggested-action','document-send-symbolic')); actions.append(button(tr('Partager du texte'),lambda:self.navigate('text'))); hero.append(actions)
        section(root,tr('Connexion'))
        self.connection=card(); root.append(self.connection); line=box(spacing=12); self.conn_icon=icon('network-offline-symbolic',24,'ts-glyph'); line.append(self.conn_icon); info=box(True,4,hexpand=True); self.conn_text=label(tr('Vérification en cours…'),'heading',True); info.append(self.conn_text); self.conn_detail=label(tr('Lecture de l’état local de Tailscale.'),'dim-label',True); info.append(self.conn_detail); line.append(info); self.connection.append(line)
        diag=button(tr('Diagnostic réseau'),lambda:self.navigate('settings'), 'flat','network-wired-symbolic'); diag.set_halign(Gtk.Align.START); self.connection.append(diag)
        section(root,tr('Activité récente'))
        stats=Gtk.Grid(column_homogeneous=True,column_spacing=10); root.append(stats); self.stats=[]
        for i,(name,symbol) in enumerate([(tr('Envois'),'go-up-symbolic'),(tr('Réceptions'),'go-down-symbolic'),(tr('Volume connu'),'drive-harddisk-symbolic')]):
            c=card(spacing=6); top=box(spacing=6); top.append(icon(symbol,18,'ts-glyph')); top.append(label(name,'dim-label',True,hexpand=True)); c.append(top); v=label('—','ts-stat',True); c.append(v); stats.attach(c,i,0,1,1); self.stats.append(v)
        line=box(); line.append(label(tr('Derniers transferts'),'ts-section',hexpand=True)); line.append(button(tr('Tout afficher'),lambda:self.navigate('history'),'flat')); root.append(line); self.recent=box(True,8); root.append(self.recent)
    def build_send(self):
        root=self.page('send'); self.heading(root,tr('Envoyer'),tr('Sélectionne les fichiers, choisis un appareil et confirme le transfert.'))
        dest=card(); root.append(dest); line=box(); line.append(label(tr('Destinataire'),'ts-section',hexpand=True)); self.star=icon_button('starred-symbolic',tr('Définir comme favori'),self.favorite); line.append(self.star); dest.append(line); self.device_list=box(True,6); dest.append(self.device_list); self.device_hint=label(tr('Recherche des appareils personnels…'),'dim-label',True); dest.append(self.device_hint)
        drop=box(True,10); drop.add_css_class('ts-drop'); drop.set_halign(Gtk.Align.FILL); root.append(drop); drop.append(icon('folder-open-symbolic',36,'ts-glyph')); center=label(tr('Dépose tes fichiers ici'),'title-2',True); center.set_halign(Gtk.Align.CENTER); drop.append(center); hint=label(tr('Fichiers et dossiers · les dossiers sont archivés en ZIP.'),'dim-label',True); hint.set_halign(Gtk.Align.CENTER); drop.append(hint)
        action=box(spacing=8); action.set_halign(Gtk.Align.CENTER); action.append(button(tr('Fichiers…'),lambda:self.choose(False),'suggested-action')); action.append(button(tr('Dossiers…'),lambda:self.choose(True))); drop.append(action)
        if hasattr(Gdk,'FileList'):
            target=Gtk.DropTarget.new(GObject.TYPE_NONE,Gdk.DragAction.COPY); target.set_gtypes([Gdk.FileList,Gio.File]); target.connect('drop',lambda ctl,value,x,y:(drop.remove_css_class('drag-active'),self.on_drop(ctl,value,x,y))[1]); target.connect('enter',lambda *_:(drop.add_css_class('drag-active'),Gdk.DragAction.COPY)[1]); target.connect('leave',lambda *_:drop.remove_css_class('drag-active')); drop.add_controller(target)
        line=box(); self.path_count=label(tr('0 élément'),'ts-section',hexpand=True); line.append(self.path_count); line.append(button(tr('Vider'),self.clear_paths,'flat')); root.append(line); self.path_list=box(True,6); root.append(self.path_list)
        foot=box(); foot.append(label(tr('Originaux conservés · chiffrement Tailscale'),'dim-label',True,hexpand=True)); self.send_button=button(tr('Envoyer'),self.send,'suggested-action','document-send-symbolic'); foot.append(self.send_button); root.append(foot); self.render_paths()
    def build_receive(self):
        root=self.page('receive'); self.heading(root,tr('Réception'),tr('Tous les fichiers reçus restent sur ton ordinateur.'))
        c=card(); root.append(c); line=box(); line.append(icon('folder-download-symbolic',36,'ts-glyph')); text=box(True,3,hexpand=True); text.append(label(tr('Dossier Taildrop'),'title-3')); self.receive_state=label(tr('État du récepteur inconnu'),'dim-label',True); text.append(self.receive_state); line.append(text); c.append(line); open_btn=button(tr('Ouvrir dans Nautilus'),self.open_folder,'suggested-action','folder-open-symbolic'); open_btn.set_halign(Gtk.Align.START); c.append(open_btn)
        section(root,tr('Fichiers reçus récemment'),tr('Les fichiers déplacés ou supprimés restent dans l’historique, mais leurs actions ne sont plus disponibles.')); self.receive_list=box(True,8); root.append(self.receive_list)
    def build_text(self):
        root=self.page('text'); self.heading(root,tr('Texte et liens'),tr('Envoie une note, une URL ou ton presse-papiers à la demande.'))
        dest=card(); root.append(dest); section(dest,tr('Destinataire')); self.text_picker=Gtk.DropDown(hexpand=True); self.text_picker.connect('notify::selected',self.text_controls); dest.append(self.text_picker)
        set_accessible_label(self.text_picker, tr('Destinataire'))
        line=box(); line.append(button(tr('Coller'),self.paste_text,'flat','edit-paste-symbolic')); line.append(button(tr('Copier'),self.copy_text,'flat','edit-copy-symbolic')); line.append(button(tr('Ouvrir un texte…'),self.choose_text,'flat','document-open-symbolic')); root.append(line)
        scroll=Gtk.ScrolledWindow(min_content_height=220); scroll.set_has_frame(False); scroll.set_overflow(Gtk.Overflow.HIDDEN); scroll.add_css_class('ts-editor'); self.editor=Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR,top_margin=14,bottom_margin=14,left_margin=14,right_margin=14); scroll.set_child(self.editor); root.append(scroll); self.buf=self.editor.get_buffer()
        set_accessible_label(self.editor, tr('Texte et liens'))
        self.buf.connect('changed',self.text_changed); self.text_size=label(tr('0 o / 1 Mio'),'dim-label'); root.append(self.text_size)
        self.text_progress=Gtk.ProgressBar(show_text=True,visible=False); root.append(self.text_progress)
        foot=box(); foot.append(label(tr('Aucun texte partagé automatiquement.'),'dim-label',True,hexpand=True)); self.cancel_text=button(tr('Annuler'),lambda:self.text_cancel and self.text_cancel.set()); self.cancel_text.set_visible(False); foot.append(self.cancel_text); self.text_send=button(tr('Envoyer le texte'),self.send_text,'suggested-action'); foot.append(self.text_send); root.append(foot); self.text_controls()
    def build_history(self):
        root=self.page('history'); self.heading(root,tr('Historique'),tr('Retrouve les échanges récents, leurs résultats et les actions disponibles.'))
        self.search=Gtk.SearchEntry(placeholder_text=tr('Rechercher un fichier…'),hexpand=True); root.append(self.search); self.search.connect('search-changed',lambda *_:self.render_history())
        set_accessible_label(self.search, tr('Rechercher un fichier…'))
        filters=box(); self.direction=Gtk.DropDown.new_from_strings([tr('Tous'),tr('Envois'),tr('Réceptions')]); self.outcome=Gtk.DropDown.new_from_strings([tr('Tous les états'),tr('Confirmés'),tr('Échecs'),tr('Annulés')]); filters.append(self.direction); filters.append(self.outcome); filters.append(button(tr('Effacer…'),self.erase_history,'flat')); root.append(filters); self.direction.connect('notify::selected',lambda *_:self.render_history()); self.outcome.connect('notify::selected',lambda *_:self.render_history())
        set_accessible_label(self.direction, tr('Sens du transfert'))
        set_accessible_label(self.outcome, tr('Résultat du transfert'))
        self.history_count=label(tr('Chargement…'),'dim-label'); root.append(self.history_count); self.history_list=box(True,8); root.append(self.history_list)
    def build_settings(self):
        root=self.page('settings'); self.heading(root,tr('Préférences'),tr('Personnalise SendSpan et vérifie ton installation.'))
        self.build_setup(root)
        c=card(); root.append(c); section(c,tr('Apparence'),tr('Suit le thème du système par défaut.')); self.theme=Gtk.DropDown.new_from_strings([tr('Système'),tr('Clair'),tr('Sombre')]); c.append(self.theme)
        set_accessible_label(self.theme, tr('Thème'))
        themefile=FAVORITE.parent/'theme'; self.themefile=themefile
        try: theme=themefile.read_text().strip()
        except OSError: theme='system'
        self.theme.set_selected({'system':0,'light':1,'dark':2}.get(theme,0)); self.apply_theme(False); self.theme.connect('notify::selected',lambda *_:self.apply_theme(True))
        section(c,tr('Langue de l’application'),tr('Redémarre SendSpan pour appliquer la langue.'))
        lang_picker=Gtk.DropDown.new_from_strings([tr('Système'),'Français','English']); lang_picker.set_selected({'system':0,'fr':1,'en':2}[language_setting()]); c.append(lang_picker)
        set_accessible_label(lang_picker, tr('Langue de l’application'))
        def change_language(picker,*_args):
            try:
                set_language(('system','fr','en')[picker.get_selected()]); self.toast(tr('Redémarre SendSpan pour appliquer la langue.'))
            except (OSError,IndexError) as e: self.toast(e)
        lang_picker.connect('notify::selected',change_language)

        preview_row=Adw.SwitchRow(title=tr('Afficher les miniatures'),subtitle=tr('Aperçus des photos reçues dans Accueil, Réception et Historique.'),active=self.previews_enabled); group=Adw.PreferencesGroup(); group.add(preview_row); c.append(group); preview_row.connect('notify::active',self.toggle_previews)
        self.outgoing_row=Adw.SwitchRow(title=tr('Inclure les photos envoyées'),subtitle=tr('Aussi dans la sélection avant envoi. Désactivé par défaut.'),active=self.outgoing_previews,sensitive=self.previews_enabled); group.add(self.outgoing_row); self.outgoing_row.connect('notify::active',self.toggle_outgoing)
        compact_row=Adw.SwitchRow(title=tr('Historique compact'),subtitle=tr('Réduit les espacements sans masquer les actions.'),active=self.compact_history); group.add(compact_row); compact_row.connect('notify::active',self.toggle_density)
        c=card(); root.append(c); section(c,tr('Appareil favori')); self.fav_label=label(tr('Favori : non défini'),'dim-label',True); c.append(self.fav_label); controls=box(spacing=8); controls.append(button(tr('Choisir dans Envoyer'),lambda:self.navigate('send'))); controls.append(button(tr('Réinitialiser'),self.reset_favorite,'flat')); c.append(controls)
        c=card(); root.append(c); section(c,tr('Diagnostic réseau'),tr('Lecture seule · aucun réglage VPN modifié.')); self.diag_button=button(tr('Lancer le diagnostic'),self.run_diagnostic,'suggested-action','network-wired-symbolic'); self.diag_button.set_halign(Gtk.Align.START); c.append(self.diag_button); self.diag_output=Gtk.TextView(editable=False,monospace=True,wrap_mode=Gtk.WrapMode.WORD_CHAR,top_margin=8,bottom_margin=8,left_margin=8,right_margin=8); scroll=Gtk.ScrolledWindow(min_content_height=180); scroll.set_has_frame(False); scroll.set_overflow(Gtk.Overflow.HIDDEN); scroll.add_css_class('ts-editor'); scroll.set_child(self.diag_output); c.append(scroll); c.append(button(tr('Copier le rapport'),lambda:self.copy(self.diag_output.get_buffer().get_text(self.diag_output.get_buffer().get_start_iter(),self.diag_output.get_buffer().get_end_iter(),True)),'flat','edit-copy-symbolic'))
        c=card(); root.append(c); section(c,tr('Actualisation'),tr('Choisis comment le journal local est rafraîchi.')); group=Adw.PreferencesGroup(); row=Adw.SwitchRow(title=tr('Actualiser automatiquement l’historique'),subtitle=tr('Toutes les 4 secondes au premier plan.'),active=self.auto_history); group.add(row); c.append(group); row.connect('notify::active',self.toggle_auto_history)
        c=card(); root.append(c); section(c,tr('Raccourcis clavier'),tr('Disponibles dans la fenêtre SendSpan.')); group=Adw.PreferencesGroup(); c.append(group)
        for _,title,_,display in SHORTCUTS:
            row = Adw.ActionRow(use_markup=False)
            row.set_title(title)
            key = label(display, 'dim-label')
            key.add_css_class('monospace')
            row.add_suffix(key)
            group.add(row)
        c=card(); root.append(c); section(c,tr('À propos de SendSpan') ,tr('Version {version} · GTK4 + Libadwaita · données locales.').format(version=VERSION)); c.append(label(tr('Moteur de transfert Taildrop. Aucun compte supplémentaire et aucun serveur SendSpan.'),'dim-label',True))
    def build_setup(self,root):
        c=card(); root.append(c); section(c,tr('Configuration guidée'),tr('Configure ton raccourci Samsung et vérifie les prérequis, sans changer le VPN.'))
        group=Adw.PreferencesGroup(); c.append(group)
        self.setup_vpn=Adw.ActionRow(title=tr('1. Connexion Tailscale'),subtitle=tr('Vérification en cours…')); group.add(self.setup_vpn)
        self.setup_rx=Adw.ActionRow(title=tr('2. Réception automatique'),subtitle=tr('Vérification en cours…')); group.add(self.setup_rx)
        self.setup_current=Adw.ActionRow(title=tr('3. Téléphone du raccourci Nautilus'),subtitle=tr('Lecture de la configuration…')); group.add(self.setup_current)
        self.setup_picker=Gtk.DropDown.new_from_strings([tr('Recherche des appareils…')]); self.setup_picker.set_sensitive(False); c.append(self.setup_picker)
        set_accessible_label(self.setup_picker, tr('3. Téléphone du raccourci Nautilus'))
        self.setup_picker.connect('notify::selected',lambda *_:self.setup_controls())
        actions=box(spacing=8); self.setup_apply=button(tr('Enregistrer le téléphone'),self.apply_setup,'suggested-action','emblem-ok-symbolic'); self.setup_apply.set_sensitive(False); actions.append(self.setup_apply); actions.append(button(tr('Actualiser'),self.refresh_all,'flat','view-refresh-symbolic')); c.append(actions)
        c.append(label(tr('Sur le téléphone, connecte Tailscale au même compte. Active Send Files dans la console si nécessaire. L’état en ligne reste indicatif.'),'dim-label',True))
        links=box(spacing=8); links.append(button(tr('Console Tailscale'),lambda:self.open_setup_url('https://login.tailscale.com/admin/settings/general'),'flat','web-browser-symbolic')); links.append(button(tr('Guide Taildrop'),lambda:self.open_setup_url('https://tailscale.com/docs/features/taildrop'),'flat','help-browser-symbolic')); c.append(links)
        self.setup_hint=label(tr('Aucun réglage réseau n’est modifié.'),'dim-label',True); c.append(self.setup_hint)
    def open_setup_url(self,url):
        try: Gio.AppInfo.launch_default_for_uri(url,None)
        except GLib.Error as e:self.toast(e)
    def render_setup(self):
        running=self.status.get('backend')=='Running'; receiving=self.status.get('receiver')=='active'; current=read_target(SAMSUNG)
        self.setup_vpn.set_subtitle(tr('Connecté') if running else tr('Connecte Tailscale sur les deux appareils, puis actualise.'))
        self.setup_rx.set_subtitle(tr('Service actif — effectue un envoi test depuis le téléphone.') if receiving else tr('Service inactif ou inconnu — consulte le diagnostic réseau.'))
        self.setup_devices=android_choices(self.devices) if running else []
        name=next((d['name'] for d in self.setup_devices if d['ip']==current),current)
        self.setup_current.set_subtitle((tr('Configuré : ')+GLib.markup_escape_text(name)) if current else tr('Aucun téléphone configuré.'))
        names=[d['name']+' · '+d['ip']+(tr(' · en ligne') if d['online'] else tr(' · état incertain')) for d in self.setup_devices]
        self.setup_picker.set_model(Gtk.StringList.new(names or [tr('Aucun téléphone Android personnel détecté')]))
        self.setup_picker.set_selected(next((i for i,d in enumerate(self.setup_devices) if d['ip']==current),0)); self.setup_controls()
    def setup_controls(self):
        if not hasattr(self,'setup_apply'):return
        ready=bool(self.setup_devices) and not self.loading and not self.setup_busy
        self.setup_picker.set_sensitive(ready); self.setup_apply.set_sensitive(ready and self.setup_picker.get_selected()<len(self.setup_devices))
    def apply_setup(self):
        i=self.setup_picker.get_selected()
        if self.setup_busy or self.loading or i>=len(self.setup_devices):return
        ip=self.setup_devices[i]['ip']; name=self.setup_devices[i]['name']; self.setup_busy=True; self.setup_controls(); self.setup_hint.set_text(tr('Vérification du téléphone…'))
        def work():configure_target(ip,discover(),SAMSUNG)
        def done(_result,error):
            self.setup_busy=False; self.setup_controls()
            if error:self.setup_hint.set_text(str(error)); self.toast(error); return
            self.setup_hint.set_text(tr('Téléphone enregistré : ')+name+tr('. Le raccourci Nautilus et la topbar utilisent ce choix. Le favori reste indépendant.'))
            self.toast(tr('Téléphone enregistré.')); self.refresh_devices()
        self.job(work,done)
    def toggle_auto_history(self,row,*_):
        enabled=row.get_active()
        if enabled==self.auto_history:return
        try:save_previews(self.auto_history_file,enabled)
        except OSError as e:row.set_active(self.auto_history); self.toast(e); return
        self.auto_history=enabled
        self.update_history_timer()
        if enabled:self.refresh_history(force=True)
    def toggle_previews(self,row,*_):
        enabled=row.get_active()
        if enabled==self.previews_enabled:return
        try:save_previews(self.preview_file,enabled)
        except OSError as e:
            row.set_active(self.previews_enabled); self.toast(tr('Préférence non enregistrée : ')+str(e)); return
        self.previews_enabled=enabled
        self.outgoing_row.set_sensitive(enabled)
        self.reset_previews()
    def toggle_outgoing(self,row,*_):
        enabled=row.get_active()
        if enabled==self.outgoing_previews:return
        try:save_previews(self.outgoing_file,enabled)
        except OSError as e:
            row.set_active(self.outgoing_previews); self.toast(tr('Préférence non enregistrée : ')+str(e)); return
        self.outgoing_previews=enabled; self.reset_previews()
    def toggle_density(self,row,*_):
        enabled=row.get_active()
        if enabled==self.compact_history:return
        try:save_previews(self.density_file,enabled)
        except OSError as e:
            row.set_active(self.compact_history); self.toast(tr('Préférence non enregistrée : ')+str(e)); return
        self.compact_history=enabled; self.invalidate_history('history')
    def reset_previews(self):
        # Invalidate outstanding callbacks and discard cached pixel data.
        self.preview_generation.set(); self.preview_generation=threading.Event()
        self.preview_pending.clear(); self.preview_cache.clear()
        for container in (self.receive_list, self.recent, self.history_list):
            empty(container)
        self.invalidate_history(*HISTORY_PAGES)
        self.render_paths()
    def apply_theme(self,persist):
        index=self.theme.get_selected(); scheme=[Adw.ColorScheme.DEFAULT,Adw.ColorScheme.FORCE_LIGHT,Adw.ColorScheme.FORCE_DARK][min(index,2)]; Adw.StyleManager.get_default().set_color_scheme(scheme)
        if persist:
            try:
                self.themefile.parent.mkdir(parents=True,exist_ok=True,mode=0o700); self.themefile.write_text(['system','light','dark'][min(index,2)])
            except OSError as e: self.toast(e)
    def refresh_all(self):
        self.refresh_history(force=True); self.refresh_devices()
    def selected(self,picker=None):
        if picker is None:return self.send_ip if any(d['ip']==self.send_ip for d in self.devices) else ''
        i=picker.get_selected(); return self.devices[i]['ip'] if i<len(self.devices) else ''
    def refresh_devices(self):
        if self.loading or self.setup_busy:return
        self.loading=True; self.setup_controls(); self.refresh_button.set_sensitive(False); self.selection_changed(); self.text_controls(); old=self.selected(); oldtext=self.selected(self.text_picker); self.device_hint.set_text(tr('Actualisation…'))
        def done(result,error):
            self.loading=False; self.refresh_button.set_sensitive(True)
            old_names = {d['ip']: d['name'] for d in self.devices}
            self.status,self.devices,self.last_error=result if not error else ({},[],error)
            try: self.fav=FAVORITE.read_text().strip()
            except OSError: self.fav=''
            names=[d['name']+' · '+d['os']+(tr(' · en ligne') if d['online'] else tr(' · hors ligne / inconnu')) for d in self.devices] or [tr('Aucun appareil disponible')]
            self.send_ip=self.devices[preferred(self.devices,old)]['ip'] if self.devices else ''
            self.text_picker.set_model(Gtk.StringList.new(names)); self.text_picker.set_selected(preferred(self.devices,oldtext) if self.devices else 0); self.text_picker.set_sensitive(bool(self.devices)); self.render_devices()
            running=self.status.get('backend')=='Running'; receiving=self.status.get('receiver')=='active'; phone=self.status.get('phone')=='online'
            self.sidebar_state.set_text(tr('Tailscale connecté') if running else tr('Tailscale non connecté')); self.sidebar_indicator.set_from_icon_name('emblem-ok-symbolic' if running else 'network-offline-symbolic'); self.conn_icon.set_from_icon_name('emblem-ok-symbolic' if running else 'network-offline-symbolic');
            for indicator in (self.sidebar_indicator,self.conn_icon):
                indicator.remove_css_class('ts-good'); indicator.remove_css_class('ts-warn'); indicator.add_css_class('ts-good' if running else 'ts-warn')
            self.conn_text.set_text(tr('Ton espace est connecté.') if running else tr('Connexion à vérifier.')); self.conn_detail.set_text((tr('Samsung signalé en ligne') if phone else tr('Samsung hors ligne ou état inconnu'))+'  ·  '+(tr('Réception active') if receiving else tr('Réception inactive ou inconnue'))); self.receive_state.set_text(tr('Réception automatique active') if receiving else tr('Récepteur inactif ou état inconnu')); self.device_hint.set_text(self.last_error or (tr('État indicatif · envois confirmés parmi les 200 dernières entrées du journal.') if self.devices else tr('Aucun autre appareil personnel détecté.'))); self.fav_label.set_text(tr('Favori : ')+next((d['name'] for d in self.devices if d['ip']==self.fav),self.fav or tr('Samsung par défaut'))); self.selection_changed(); self.text_controls(); self.render_setup()
            if old_names != {d['ip']: d['name'] for d in self.devices}:
                self.invalidate_history(*HISTORY_PAGES)
        self.job(lambda:inspect_status(False),done)
    def favorite(self):
        try:
            save_favorite(self.selected()); self.fav=self.selected(); self.fav_label.set_text(tr('Favori : ')+next(d['name'] for d in self.devices if d['ip']==self.fav)); self.selection_changed(); self.toast(tr('Appareil favori enregistré.'))
        except (OSError,ValueError,StopIteration) as e: self.toast(e)
    def reset_favorite(self):
        try: FAVORITE.unlink(missing_ok=True); self.fav=''; self.fav_label.set_text(tr('Favori : Samsung par défaut')); self.send_ip=self.devices[preferred(self.devices)]['ip'] if self.devices else ''; self.text_picker.set_selected(preferred(self.devices)); self.selection_changed(); self.toast(tr('Favori réinitialisé.'))
        except OSError as e: self.toast(e)
    def choose_device(self,ip):
        if self.loading or not any(d['ip']==ip for d in self.devices):return
        self.send_ip=ip; self.selection_changed()
    def render_devices(self):
        signature=tuple((d['ip'],d['name'],d['os'],d['online'],peer_totals(self.rows,d['ip'])) for d in self.devices)
        if signature==self.device_signature:
            self.selection_changed(); return
        self.device_signature=signature
        empty(self.device_list); self.device_buttons={}
        if not self.devices:
            self.device_list.append(label(tr('Aucun destinataire disponible.'),'dim-label',True)); return
        for d in self.devices:
            ip=d['ip']; b=Gtk.Button(hexpand=True); b.add_css_class('ts-device'); b.set_tooltip_text(ip)
            line=box(spacing=10); line.append(icon(device_icon(d['os']),26,'ts-glyph'))
            detail=box(True,3,hexpand=True); detail.append(label(d['name'],'ts-device-name',True)); n,volume=peer_totals(self.rows,ip)
            detail.append(label(f"{d['os']} · {n}{tr(' envoi(s) · ')}{sizefmt(volume)}{tr(' connus')}",'dim-label',True)); line.append(detail)
            status=box(True,4); status.set_valign(Gtk.Align.CENTER); status.append(state_label(tr('En ligne') if d['online'] else tr('État incertain'),'good' if d['online'] else 'warn')); mark=icon('emblem-ok-symbolic',16,'ts-good'); mark.set_opacity(0); status.append(mark); line.append(status)
            b.set_child(line); b.connect('clicked',lambda _b,ip=ip:self.choose_device(ip)); self.device_list.append(b); self.device_buttons[ip]=(b,mark)
        self.selection_changed()
    def selection_changed(self,*_):
        if not hasattr(self,'send_button'): return
        chosen=self.selected(); self.send_button.set_sensitive(bool(chosen and self.paths and not self.loading and not self.file_busy and not self.text_busy)); self.star.set_sensitive(bool(chosen and not self.loading)); self.star.set_icon_name('starred-symbolic' if chosen and chosen==self.fav else 'non-starred-symbolic')
        for ip,(b,mark) in self.device_buttons.items():
            b.set_sensitive(not self.loading); mark.set_opacity(1 if ip==chosen else 0)
            if ip==chosen:b.add_css_class('ts-selected')
            else:b.remove_css_class('ts-selected')
    def on_drop(self,_controller,value,_x,_y):
        files=value.get_files() if hasattr(value,'get_files') else [value]; self.add_paths([f.get_path() for f in files]); return True
    def add_paths(self,paths):
        self.paths,bad=collect_paths(self.paths,paths); self.render_paths()
        if bad:self.toast(f"{bad}{tr(' élément(s) non local(aux) ou non pris en charge.')}")
    def clear_paths(self): self.paths=[]; self.render_paths()
    def choose(self,folder):
        dlg=Gtk.FileChooserNative.new(tr('Ajouter des éléments'),self,Gtk.FileChooserAction.SELECT_FOLDER if folder else Gtk.FileChooserAction.OPEN,tr('Ajouter'),tr('Annuler')); dlg.set_select_multiple(True)
        def response(d,r):
            if r==Gtk.ResponseType.ACCEPT:
                m=d.get_files(); self.add_paths([m.get_item(i).get_path() for i in range(m.get_n_items())])
            d.destroy()
        dlg.connect('response',response); dlg.show()
    def render_paths(self):
        empty(self.path_list); self.path_count.set_text(f"{len(self.paths)}{tr(' élément(s) sélectionné(s)')}")
        if not self.paths: self.path_list.append(label(tr('Aucun élément pour le moment.'),'dim-label'))
        for i,p in enumerate(self.paths):
            c=card(False,10); c.append(self.preview(p,incoming=False) if i<8 else icon(file_icon(p),23,'ts-glyph')); text=box(True,3,hexpand=True); text.append(label(Path(p).name,'heading',True)); sub=label(str(Path(p).parent),'dim-label'); sub.set_ellipsize(Pango.EllipsizeMode.MIDDLE); sub.set_max_width_chars(40); text.append(sub); c.append(text); c.append(icon_button('window-close-symbolic',tr('Retirer'),lambda path=p:self.remove_path(path))); self.path_list.append(c)
        self.selection_changed()
    def remove_path(self,path): self.paths.remove(path); self.render_paths()
    def build_transfer_strip(self,parent):
        self.transfer_strip=box(True,7); self.transfer_strip.add_css_class('ts-transfer-strip'); self.transfer_strip.add_css_class('card'); parent.append(self.transfer_strip); self.transfer_strip.set_visible(False)
        top=box(spacing=10); top.append(icon('document-send-symbolic',22,'ts-glyph')); info=box(True,3,hexpand=True); self.file_title=label(tr('Transfert'),'heading',True); self.file_name=label(tr('Préparation…'),'dim-label',True); info.append(self.file_title); info.append(self.file_name); top.append(info)
        self.file_stop=button(tr('Annuler'),self.stop_file); self.file_stop.set_valign(Gtk.Align.CENTER); top.append(self.file_stop); self.file_dismiss=icon_button('window-close-symbolic',tr('Masquer le résultat'),lambda:self.transfer_strip.set_visible(False)); self.file_dismiss.set_visible(False); top.append(self.file_dismiss); self.transfer_strip.append(top)
        self.file_bar=Gtk.ProgressBar(show_text=True); self.transfer_strip.append(self.file_bar); self.file_total=Gtk.ProgressBar(show_text=True); self.transfer_strip.append(self.file_total); self.file_detail=label('','dim-label',True); self.file_detail.set_selectable(True); self.transfer_strip.append(self.file_detail)
    def stop_file(self):
        if self.file_busy:
            self.file_cancel.set(); self.file_stop.set_sensitive(False); self.file_detail.set_text(tr('Annulation en cours…'))
    def send(self):
        target=self.selected()
        if not target or not self.paths or self.loading or self.file_busy or self.text_busy:return
        self.start_file_transfer(list(self.paths),target,restore=True)
    def start_file_transfer(self,paths,target,restore=False):
        if self.file_busy or self.text_busy or self.loading or not paths:
            self.toast(tr('Un transfert ou une actualisation est déjà en cours.')); return
        if target not in {d['ip'] for d in self.devices}:
            self.toast(tr('Destinataire indisponible : actualise les appareils.')); return
        paths=list(paths); self.file_busy=True; self.file_cancel=threading.Event(); self.mailbox=ProgressMailbox(); self.file_fraction=None
        if restore:self.clear_paths()
        self.selection_changed(); self.text_controls(); self.transfer_strip.set_visible(True); self.file_stop.set_visible(True); self.file_stop.set_sensitive(True); self.file_dismiss.set_visible(False); self.file_bar.set_visible(True); self.file_total.set_visible(True)
        name=next((d['name'] for d in self.devices if d['ip']==target),target); self.file_title.set_text(tr('Envoi vers ')+name); self.file_name.set_text(tr('Préparation…')); self.file_detail.set_text(''); self.file_bar.set_fraction(0); self.file_bar.set_text(tr('En cours…')); self.file_total.set_fraction(0); self.file_total.set_text(tr('Sélection · 0 %'))
        cancel=self.file_cancel; mailbox=self.mailbox
        def tick():
            if not self.file_busy or self.closed:return False
            update=mailbox.take()
            if update and not cancel.is_set():
                current,detail,fraction,overall=update; self.file_name.set_text(current); self.file_detail.set_text(detail[:600]); self.file_fraction=fraction
                if fraction is None:self.file_bar.set_text(tr('En cours…'))
                else:self.file_bar.set_fraction(fraction); self.file_bar.set_text(f'{fraction:.0%}')
                self.file_total.set_fraction(overall); self.file_total.set_text(f"{tr('Sélection (par élément) · ')}{overall:.0%}")
            if self.file_fraction is None and not cancel.is_set():self.file_bar.pulse()
            return True
        timer=GLib.timeout_add(100,tick)
        def done(result,error):
            GLib.source_remove(timer); self.file_busy=False; self.file_stop.set_visible(False); self.file_dismiss.set_visible(True)
            status,count,message=result if not error else ('error',0,error)
            self.file_title.set_text({'ok':tr('Transfert terminé'),'cancel':tr('Transfert annulé'),'error':tr('Transfert interrompu')}.get(status,tr('Transfert terminé'))); self.file_name.set_text(f"{count}/{len(paths)}{tr(' élément(s) confirmé(s)')}"); self.file_detail.set_text(message[:1600]); self.file_bar.set_visible(False); self.file_total.set_fraction(count/len(paths)); self.file_total.set_text(f"{count}/{len(paths)}{tr(' confirmé(s)')}")
            if restore and count<len(paths):self.add_paths(paths[count:])
            self.selection_changed(); self.text_controls(); self.refresh_history(force=True); self.toast(self.file_title.get_text())
        self.job(lambda:run_transfer([Path(p) for p in paths],target,cancel,mailbox.put),done)
    def update_history_timer(self):
        running = not self.closed and self.is_active() and self.auto_history
        if running and self.history_timer is None:
            self.history_timer = GLib.timeout_add_seconds(4, self.poll_history)
        elif not running and self.history_timer is not None:
            GLib.source_remove(self.history_timer)
            self.history_timer = None

    def history_activity_changed(self, *_):
        self.update_history_timer()
        if self.is_active() and not self.closed and not self.history_forcing:
            self.refresh_history(force=True)

    def poll_history(self):
        self.refresh_history()
        return True

    def invalidate_history(self, *pages):
        self.history_dirty.update(pages)
        self.render_visible_history()

    def render_visible_history(self):
        page = self.stack.get_visible_child_name()
        if page in self.history_dirty:
            {'home': self.render_home, 'receive': self.render_receive,
             'history': self.render_history}[page]()
            self.history_dirty.discard(page)

    def refresh_history(self,force=False):
        if self.history_loading:
            self.history_force_pending |= force
            return
        self.history_loading = True
        self.history_forcing = force
        old_signature, old_paths, old_drop = self.history_signature, self.history_paths, self.drop_dir

        def work():
            rows = entries()
            drop = old_drop
            if force or drop is None:
                try:
                    drop = destination()
                except Exception:
                    drop = None
            signature = tuple(tuple(row) for row in rows)
            paths = old_paths
            if force or signature != old_signature or drop != old_drop:
                paths = history_path_signature(rows)
            return rows, drop, signature, paths

        def done(result,error):
            self.history_loading = False
            self.history_forcing = False
            if error:
                if force:
                    self.toast(error)
            else:
                rows, drop, signature, paths = result
                if (signature, drop, paths) != (old_signature, old_drop, old_paths):
                    self.rows, self.drop_dir = rows, drop
                    self.history_signature, self.history_paths = signature, paths
                    self.invalidate_history(*HISTORY_PAGES)
                    if signature != old_signature:
                        self.render_devices()
            if self.history_force_pending:
                self.history_force_pending = False
                self.refresh_history(force=True)
        self.job(work,done)

    def preview(self,path,incoming=True):
        fallback=icon(file_icon(path),22,'ts-glyph')
        if not preview_allowed(self.previews_enabled,self.outgoing_previews,incoming) or (incoming and not self.drop_dir):return fallback
        dest=self.drop_dir if incoming else None
        key=thumbnail_key(path,dest)
        if key is None:return fallback
        holder=Gtk.Overlay(); holder.set_size_request(52,52); holder.set_valign(Gtk.Align.CENTER); holder.set_halign(Gtk.Align.CENTER); holder.set_overflow(Gtk.Overflow.HIDDEN); holder.add_css_class('ts-preview'); holder.set_child(fallback)
        def apply_to(w,texture):
            if texture is None:return
            picture=Gtk.Picture.new_for_paintable(texture); picture.set_can_shrink(True); picture.set_content_fit(Gtk.ContentFit.COVER); picture.set_halign(Gtk.Align.FILL); picture.set_valign(Gtk.Align.FILL); w.get_child().set_opacity(0); w.add_overlay(picture); w.set_measure_overlay(picture,False); w.set_clip_overlay(picture,True)
        if key in self.preview_cache:
            self.preview_cache.move_to_end(key); apply_to(holder,self.preview_cache[key]); return holder
        if key in self.preview_pending:
            self.preview_pending[key]=[w for w in self.preview_pending[key] if w.get_root() is not None][-5:]+[holder]; return holder
        if len(self.preview_pending)>=48:return holder
        self.preview_pending[key]=[holder]; generation=self.preview_generation
        def work():
            if generation.is_set():return
            try:
                data=thumbnail_png(key,dest)
                texture=Gdk.Texture.new_from_bytes(GLib.Bytes.new(data)) if data else None
            except Exception:texture=None
            def done():
                if self.closed or generation.is_set() or not self.previews_enabled:return False
                targets=self.preview_pending.pop(key,[])
                self.preview_cache[key]=texture
                while len(self.preview_cache)>64:self.preview_cache.popitem(last=False)
                for w in targets:
                    if w.get_parent() is not None and texture is not None:
                        apply_to(w,texture)
                return False
            GLib.idle_add(done)
        self.preview_pool.submit(work); return holder
    def row(self,r,compact=False,preview=False,dense=False):
        c=card(False,8 if dense else 10); c.add_css_class('ts-transfer');
        if dense:c.add_css_class('ts-compact')
        incoming=r['direction']=='receive'; c.append(self.preview(r['path'],incoming) if preview and r['status']=='ok' and r['path'] else icon(file_icon(r['path'] or r['label']),22,'ts-glyph')); t=box(True,2 if dense else 4,hexpand=True); t.append(label(r['label'],'heading',True)); parts=[tr('Reçu') if incoming else tr('Envoyé'),datefmt(r['ts'])]
        if r['size'] is not None: parts.append(sizefmt(r['size']))
        if r['seconds'] is not None: parts.append(f"{r['seconds']:.1f} s")
        if r['target']: parts.append(next((d['name'] for d in self.devices if d['ip']==r['target']),r['target']))
        t.append(label(' · '.join(parts),'dim-label',True)); c.append(t)
        status,kind={'ok':(tr('Confirmé'),'good'),'error':(tr('Échec'),'bad'),'cancel':(tr('Annulé'),'warn')}.get(r['status'],(str(r['status']),'')); pill=state_label(status,kind); pill.set_valign(Gtk.Align.CENTER); c.append(pill)
        if not compact:
            if r['detail']: t.append(label(r['detail'][:400],'dim-label',True))
            actions=box(spacing=5); p=r['path']
            if incoming and p and self.drop_dir and local_file(Path(p),self.drop_dir):
                actions.append(icon_button('folder-open-symbolic',tr('Afficher dans Nautilus'),lambda:self.receive_action('show',p)))
                if can_open(Path(p),self.drop_dir): actions.append(icon_button('document-open-symbolic',tr('Ouvrir'),lambda:self.receive_action('open',p)))
                actions.append(icon_button('edit-copy-symbolic',tr('Copier le chemin'),lambda:self.receive_copy(p)))
                if Path(p).suffix.lower()=='.txt': actions.append(icon_button('text-x-generic-symbolic',tr('Lire dans SendSpan'),lambda:(self.navigate('text'),self.load_text(p))))
            elif not incoming and p and r['target'] and Path(p).exists(): actions.append(button(tr('Renvoyer…'),lambda:self.resend(p,r['target']),'flat'))
            if actions.get_first_child() is not None: t.append(actions)
        return c
    def empty_state(self,parent,title,desc,symbol):
        c=card(); im=icon(symbol,40); im.set_halign(Gtk.Align.CENTER); c.append(im); l=label(title,'title-3',True); l.set_halign(Gtk.Align.CENTER); c.append(l); l=label(desc,'dim-label',True); l.set_halign(Gtk.Align.CENTER); c.append(l); parent.append(c)
    def render_home(self):
        for l,v in zip(self.stats,summary(self.rows)): l.set_text(str(v) if l!=self.stats[2] else sizefmt(v))
        empty(self.recent)
        if not self.rows: self.empty_state(self.recent,tr('Pas encore de transfert'),tr('Tes prochains échanges apparaîtront ici.'),'document-open-recent-symbolic')
        for r in self.rows[:3]: self.recent.append(self.row(r,True,True))
    def render_receive(self):
        empty(self.receive_list); rows=filter_rows(self.rows,'receive')
        if not rows:self.empty_state(self.receive_list,tr('Aucun fichier reçu pour le moment'),tr('Partage un fichier avec Tailscale depuis ton téléphone.'),'folder-download-symbolic')
        for i,r in enumerate(rows):self.receive_list.append(self.row(r,preview=i<16))
    def render_history(self):
        if not hasattr(self,'history_list'):return
        empty(self.history_list); direction=['all','send','receive'][min(self.direction.get_selected(),2)]; status=['all','ok','error','cancel'][min(self.outcome.get_selected(),3)]; rows=filter_rows(self.rows,direction,self.search.get_text(),status); self.history_count.set_text(f"{len(rows)}{tr(' entrée(s) sur ')}{len(self.rows)}")
        if not rows:self.empty_state(self.history_list,tr('Aucun résultat'),tr('Modifie les filtres ou attends un nouveau transfert.'),'edit-find-symbolic')
        for i,r in enumerate(rows):self.history_list.append(self.row(r,preview=i<16,dense=self.compact_history))
        self.history_dirty.discard('history')
    def confirm(self,title,body,action):
        d=Adw.MessageDialog(transient_for=self,modal=True,heading=title,body=body); d.add_response('cancel',tr('Annuler')); d.add_response('ok',tr('Confirmer')); d.set_response_appearance('ok',Adw.ResponseAppearance.DESTRUCTIVE); d.set_default_response('cancel'); d.set_close_response('cancel'); d.connect('response',lambda _d,r:action() if r=='ok' else None); d.present()
    def erase_history(self):
        def do():self.job(clear,lambda _r,e:self.toast(e) if e else (self.refresh_history(force=True),self.toast(tr('Historique effacé.'))))
        self.confirm(tr('Effacer l’historique ?'),tr('Les fichiers envoyés et reçus ne seront pas supprimés.'),do)
    def resend(self,path,target):
        def do():
            self.start_file_transfer([path],target)
        self.confirm(tr('Renvoyer ce fichier ?'),str(Path(path).name)+' → '+target+tr('\nLe contenu actuel du fichier sera envoyé.'),do)
    def open_folder(self):
        try: d=destination(); d.mkdir(parents=True,exist_ok=True); act('folder',None,d)
        except Exception as e:self.toast(e)
    def receive_action(self,action,path):
        try: act(action,Path(path),destination())
        except Exception as e:self.toast(e)
    def receive_copy(self,path):
        if self.drop_dir and local_file(Path(path),self.drop_dir):self.copy(path)
        else:self.toast(tr('Fichier reçu indisponible.'))
    def copy(self,text): self.get_clipboard().set(text); self.toast(tr('Copié dans le presse-papiers.'))
    def content(self):return self.buf.get_text(self.buf.get_start_iter(),self.buf.get_end_iter(),True)
    def text_changed(self,*_):
        self.text_revision+=1; self.text_controls()
    def text_controls(self,*_):
        if not hasattr(self,'text_send'):return
        n=len(self.content().encode('utf-8')); self.text_size.set_text(f"{sizefmt(n)}{tr(' / 1 Mio')}"); self.text_send.set_sensitive(bool(self.selected(self.text_picker) and self.content().strip() and n<=MAX_BYTES and not self.text_busy and not self.file_busy and not self.loading))
    def paste_text(self):
        if self.text_busy:return
        rev=self.text_revision
        def done(clip,result,*_):
            if self.closed or self.text_busy or rev!=self.text_revision:return
            try:
                text=clip.read_text_finish(result)
                if text is None: raise ValueError(tr('Aucun texte dans le presse-papiers.'))
                if len(text.encode('utf-8'))>MAX_BYTES: raise ValueError(tr('Texte trop volumineux.'))
                self.buf.set_text(text)
            except Exception as e:self.toast(e)
        self.get_clipboard().read_text_async(None,done)
    def copy_text(self): self.copy(self.content())
    def load_text(self,path):
        if self.text_busy:return
        rev=self.text_revision
        def done(value,error):
            if error:self.toast(error)
            elif not self.text_busy and rev==self.text_revision:self.buf.set_text(value)
        self.job(lambda:read_text(path),done)
    def choose_text(self):
        dlg=Gtk.FileChooserNative.new(tr('Ouvrir un texte'),self,Gtk.FileChooserAction.OPEN,tr('Ouvrir'),tr('Annuler'))
        if self.drop_dir: dlg.set_current_folder(Gio.File.new_for_path(str(self.drop_dir)))
        def response(d,r):
            if r==Gtk.ResponseType.ACCEPT:
                file=d.get_file(); p=file.get_path() if file else None
                if p:self.load_text(p)
            d.destroy()
        dlg.connect('response',response); dlg.show()
    def send_text(self):
        if self.text_busy or self.file_busy:return
        target=self.selected(self.text_picker); text=self.content()
        try: encode_text(text)
        except ValueError as e:self.toast(e);return
        if not target:return
        self.text_busy=True; self.text_cancel=threading.Event(); self.editor.set_editable(False); self.cancel_text.set_visible(True); self.text_progress.set_visible(True); self.text_controls(); self.selection_changed()
        mailbox = ProgressMailbox()
        cancel = self.text_cancel

        def tick():
            update = mailbox.take()
            if update and not cancel.is_set():
                fraction, detail = update
                if fraction is None:
                    self.text_progress.pulse()
                else:
                    self.text_progress.set_fraction(fraction)
                self.text_progress.set_text(str(detail)[:120])
            return True

        self.text_progress.set_fraction(0)
        self.text_progress.set_text('')
        timer = GLib.timeout_add(100, tick)

        def done(result,error):
            GLib.source_remove(timer)
            self.text_busy=False; self.editor.set_editable(True); self.cancel_text.set_visible(False); self.text_progress.set_visible(False); self.text_controls(); self.selection_changed(); self.toast(error or result[1]); self.refresh_history()
        self.job(lambda:share(text,target,cancel,mailbox.put),done)
    def run_diagnostic(self):
        if self.diagnosing:return
        self.diagnosing=True; self.diag_button.set_sensitive(False); self.diag_output.get_buffer().set_text(tr('Diagnostic en cours…')); target=self.selected()
        def done(result,error):
            self.diagnosing=False; self.diag_button.set_sensitive(True); self.diag_output.get_buffer().set_text(error or result)
        self.job(lambda:diagnostic(target),done)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--page',default='home',choices=[k for k,_,_ in PAGES]); p.add_argument('--paste',action='store_true'); p.add_argument('--open'); args=p.parse_args()
    GLib.set_application_name('SendSpan')
    try:
        GLib.set_prgname(APP_ID)
    except Exception:
        pass
    app=Adw.Application(application_id=APP_ID,flags=Gio.ApplicationFlags.NON_UNIQUE)
    def activate(app):
        Gtk.Window.set_default_icon_name(APP_ID)
        provider=Gtk.CssProvider(); provider.load_from_data(CSS); Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(),provider,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        win=Window(app,args.page,args.paste,args.open); win.present()
    app.connect('activate',activate); return app.run([])

if __name__=='__main__':sys.exit(main())
