"""Native NetworkManager Wi-Fi page. Signals and one explicit scan, no polling."""
import uuid

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('NM', '1.0')
from gi.repository import Gio, GLib, Gtk, NM, Pango

import control_backend as backend


def text(value, style=None):
    widget = Gtk.Label(label=value, xalign=0)
    widget.set_ellipsize(Pango.EllipsizeMode.END)
    widget.set_max_width_chars(43)
    if style:
        widget.get_style_context().add_class(style)
    return widget


def password_valid(security, value):
    size = len(value.encode('utf-8'))
    if security == 'sae':
        return 1 <= size <= 63
    return (8 <= size <= 63
            or (len(value) == 64 and all(c in '0123456789abcdefABCDEF' for c in value)))


def new_connection(ssid, security, password=None):
    connection = NM.SimpleConnection.new()
    identity = NM.SettingConnection.new()
    identity.props.id = NM.utils_ssid_to_utf8(ssid) or 'Wi-Fi'
    identity.props.uuid = str(uuid.uuid4())
    identity.props.type = NM.SETTING_WIRELESS_SETTING_NAME
    connection.add_setting(identity)
    wireless = NM.SettingWireless.new()
    wireless.props.ssid = GLib.Bytes.new(ssid)
    wireless.props.mode = 'infrastructure'
    connection.add_setting(wireless)
    if security != 'open':
        if security not in ('psk', 'sae', 'owe'):
            raise ValueError('This security mode needs the advanced connection editor')
        settings = NM.SettingWirelessSecurity.new()
        settings.props.key_mgmt = {'psk': 'wpa-psk', 'sae': 'sae', 'owe': 'owe'}[security]
        if security != 'owe':
            if not password_valid(security, password or ''):
                raise ValueError('Invalid Wi-Fi password')
            settings.props.psk = password
        connection.add_setting(settings)
    for cls in (NM.SettingIP4Config, NM.SettingIP6Config):
        settings = cls.new()
        settings.props.method = 'auto'
        connection.add_setting(settings)
    return connection


class WifiPage(Gtk.Box):
    def __init__(self, parent, launch):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.parent = parent
        self.launch = launch
        self.client = None
        self.device = None
        self.handlers = []
        self.client_handlers = []
        self.ip_handlers = []
        self.ipconfig = None
        self.ip_address = None
        self.fingerprint = None
        self.cancellable = Gio.Cancellable()
        self.closed = False
        self.updating = False
        self.timer = None
        self.connecting = False
        self.scan_inflight = False
        self.scanned_device = None
        self.dialog = None
        row = Gtk.Box(spacing=10)
        row.pack_start(text('Беспроводная сеть', 'settings-section'), True, True, 0)
        self.switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.switch.set_sensitive(False)
        self.switch.connect('notify::active', self.toggle)
        row.pack_start(self.switch, False, False, 0)
        self.pack_start(row, False, False, 0)
        self.status = text('Подключение к NetworkManager…', 'settings-muted')
        self.status.set_ellipsize(Pango.EllipsizeMode.NONE)
        self.status.set_line_wrap(True)
        self.pack_start(self.status, False, False, 0)
        self.address_card = Gtk.Box(spacing=10)
        self.address_card.get_style_context().add_class('settings-card')
        self.address_card.set_no_show_all(True)
        self.address_info = text('', 'network-address')
        self.address_info.set_line_wrap(True)
        self.address_info.set_ellipsize(Pango.EllipsizeMode.NONE)
        self.address_card.pack_start(self.address_info, True, True, 0)
        self.copy_ip = Gtk.Button(label='Копировать IP')
        self.copy_ip.connect('clicked', lambda _: self.parent.copy_text(self.ip_address, 'IP-адрес скопирован.')
                             if self.ip_address else None)
        self.address_card.pack_start(self.copy_ip, False, False, 0)
        self.pack_start(self.address_card, False, False, 0)
        row = Gtk.Box(spacing=10)
        row.pack_start(text('Доступные сети', 'settings-section'), True, True, 0)
        self.scan_button = Gtk.Button(label='Обновить')
        self.scan_button.set_sensitive(False)
        self.scan_button.connect('clicked', lambda _: self.scan())
        row.pack_start(self.scan_button, False, False, 0)
        self.pack_start(row, False, False, 0)
        self.networks = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.pack_start(self.networks, False, False, 0)
        advanced = Gtk.Button(label='Сохранённые, скрытые и корпоративные сети  ›')
        advanced.connect('clicked', lambda _: self.launch(['nm-connection-editor']))
        self.pack_start(advanced, False, False, 0)
        note = text('Поиск выполняется при открытии и по кнопке «Обновить».',
                    'settings-note')
        note.set_line_wrap(True)
        note.set_ellipsize(Pango.EllipsizeMode.NONE)
        self.pack_start(note, False, False, 0)
        self.connect('destroy', self.close)
        NM.Client.new_async(self.cancellable, self.ready)

    def close(self, *unused):
        self.closed = True
        self.cancellable.cancel()
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
        self.disconnect_device()
        for source, handler in self.client_handlers:
            source.disconnect(handler)
        self.client_handlers = []
        if self.dialog:
            self.dialog.destroy()

    def disconnect_device(self):
        for source, handler in [*self.handlers, *self.ip_handlers]:
            source.disconnect(handler)
        self.handlers = []
        self.ip_handlers = []
        self.ipconfig = None

    def ready(self, source, result):
        try:
            client = NM.Client.new_finish(result)
        except GLib.Error:
            if not self.closed:
                self.status.set_text('NetworkManager недоступен.')
            return
        if self.closed:
            return
        self.client = client
        for signal in ('notify::wireless-enabled', 'notify::wireless-hardware-enabled',
                       'device-added', 'device-removed'):
            self.client_handlers.append((client, client.connect(signal, self.schedule)))
        self.render()
        self.maybe_scan()

    def schedule(self, *unused):
        if not self.closed and self.timer is None:
            self.timer = GLib.timeout_add(150, self.update)

    def update(self):
        self.timer = None
        if not self.closed:
            self.render()
            self.maybe_scan()
        return GLib.SOURCE_REMOVE

    def maybe_scan(self):
        if (self.device and self.client.wireless_get_enabled()
                and self.client.wireless_hardware_get_enabled()
                and self.scanned_device != self.device.get_path()):
            self.scanned_device = self.device.get_path()
            self.scan()

    def render(self):
        enabled = self.client.wireless_get_enabled()
        hardware = self.client.wireless_hardware_get_enabled()
        device = next((d for d in self.client.get_devices() if isinstance(d, NM.DeviceWifi)), None)
        if device != self.device:
            self.disconnect_device()
            self.device = device
            if device:
                for signal in ('access-point-added', 'access-point-removed',
                               'notify::active-access-point', 'notify::last-scan',
                               'notify::ip4-config'):
                    self.handlers.append((device, device.connect(signal, self.schedule)))
                self.handlers.append((device, device.connect('state-changed', self.state_changed)))
        self.updating = True
        self.switch.set_active(enabled)
        self.switch.set_sensitive(bool(device) and hardware)
        self.updating = False
        self.scan_button.set_sensitive(bool(device) and enabled and hardware and not self.scan_inflight)
        self.networks.set_sensitive(not self.connecting)
        self.address_card.hide()
        self.ip_address = None
        if not device:
            self.clear_networks()
            self.status.set_text('Wi-Fi-адаптер не найден.')
            return
        if not hardware:
            self.clear_networks()
            self.status.set_text('Wi-Fi заблокирован аппаратно. Проверь клавишу самолёта или rfkill.')
            return
        if not enabled:
            self.clear_networks()
            self.scanned_device = None
            self.status.set_text('Wi-Fi выключен.')
            return
        active = device.get_active_access_point()
        active_path = active.get_path() if active else None
        if self.connecting:
            self.status.set_text('Подключение…')
        elif device.get_state() == NM.DeviceState.ACTIVATED:
            self.status.set_text(f'{device.get_iface()} · соединение активно')
            self.update_address()
        else:
            self.status.set_text('Выбери сеть для подключения.')
        items = []
        for ap in device.get_access_points():
            ssid = ap.get_ssid()
            if ssid is None:
                continue
            items.append({'ssid': bytes(ssid.get_data()), 'strength': ap.get_strength(),
                          'security': backend.security_kind(int(ap.get_flags()) & 1,
                                                            ap.get_wpa_flags(), ap.get_rsn_flags()),
                          'active': ap.get_path() == active_path, 'ap': ap})
        names = {'open': 'Открытая', 'psk': 'WPA/WPA2', 'sae': 'WPA3',
                 'owe': 'Защищённая открытая', 'enterprise': 'Корпоративная', 'wep': 'WEP'}
        selected = backend.strongest_networks(items)
        fingerprint = tuple((item['ssid'], item['security'], item['strength'], item['active'],
                             item['ap'].get_path()) for item in selected)
        if self.fingerprint == fingerprint:
            return
        focused = self.get_toplevel().get_focus()
        focused_path = getattr(focused, 'wifi_ap_path', None)
        self.clear_networks()
        self.fingerprint = fingerprint
        focus_target = None
        for item in selected:
            button = Gtk.Button()
            button.wifi_ap_path = item['ap'].get_path()
            button.get_style_context().add_class('network-row')
            if item['active']:
                button.get_style_context().add_class('selected')
            row = Gtk.Box(spacing=12)
            icon = Gtk.Image.new_from_icon_name('network-wireless-signal-excellent-symbolic'
                                               if item['strength'] > 65 else
                                               'network-wireless-signal-ok-symbolic', Gtk.IconSize.BUTTON)
            row.pack_start(icon, False, False, 0)
            captions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            name = NM.utils_ssid_to_utf8(item['ssid']) or 'Wi-Fi'
            captions.pack_start(text(name.replace('\n', ' '), 'settings-row-title'), False, False, 0)
            captions.pack_start(text('Подключено' if item['active'] else names[item['security']],
                                     'settings-muted'), False, False, 0)
            row.pack_start(captions, True, True, 0)
            row.pack_start(text(f"{item['strength']}%", 'settings-muted'), False, False, 0)
            button.add(row)
            button.set_tooltip_text(name)
            button.set_sensitive(not item['active'])
            button.connect('clicked', lambda _, item=item: self.connect_network(item))
            self.networks.pack_start(button, False, False, 0)
            if button.wifi_ap_path == focused_path and not item['active']:
                focus_target = button
        if not selected:
            self.networks.pack_start(text('Сети пока не обнаружены. Нажми «Обновить».',
                                         'settings-muted'), False, False, 0)
        self.networks.show_all()
        if focus_target and not self.connecting:
            focus_target.grab_focus()

    def clear_networks(self):
        self.fingerprint = None
        for child in self.networks.get_children():
            child.destroy()

    def update_address(self):
        config = self.device.get_ip4_config()
        if config != self.ipconfig:
            for source, handler in self.ip_handlers:
                source.disconnect(handler)
            self.ip_handlers = []
            self.ipconfig = config
            if config:
                for signal in ('notify::addresses', 'notify::gateway'):
                    self.ip_handlers.append((config, config.connect(signal, self.schedule)))
        addresses = config.get_addresses() if config else []
        if not addresses:
            return
        first = addresses[0]
        self.ip_address = first.get_address()
        gateway = config.get_gateway()
        self.address_info.set_text(f'IPv4  {self.ip_address}/{first.get_prefix()}'
                                   + (f'\nШлюз  {gateway}' if gateway else ''))
        self.address_card.show()
        for child in self.address_card.get_children():
            child.show_all()

    def state_changed(self, device, state, old_state, reason):
        if state in (NM.DeviceState.ACTIVATED, NM.DeviceState.FAILED,
                     NM.DeviceState.DISCONNECTED, NM.DeviceState.UNAVAILABLE):
            was_connecting = self.connecting
            self.connecting = False
            if was_connecting and state == NM.DeviceState.FAILED:
                self.parent.set_status('Не удалось подключиться. Проверь пароль и настройки сети.', True)
        self.schedule()

    def toggle(self, widget, parameter):
        if self.updating or not self.client:
            return
        desired = widget.get_active()
        widget.set_sensitive(False)
        self.client.dbus_set_property(backend.NM_PATH, backend.NM_NAME, 'WirelessEnabled',
                                      GLib.Variant('b', desired), 4000,
                                      self.cancellable, self.radio_changed)

    def radio_changed(self, client, result):
        try:
            client.dbus_set_property_finish(result)
        except GLib.Error:
            if not self.closed:
                self.parent.set_status('Не удалось переключить Wi-Fi. Проверь права и rfkill.', True)
        if not self.closed:
            self.schedule()

    def scan(self):
        if not self.device or self.closed or self.scan_inflight:
            return
        self.scan_inflight = True
        self.scan_button.set_sensitive(False)
        self.status.set_text('Поиск сетей…')
        self.device.request_scan_async(self.cancellable, self.scanned)

    def scanned(self, device, result):
        self.scan_inflight = False
        try:
            device.request_scan_finish(result)
        except GLib.Error:
            if not self.closed:
                self.parent.set_status('Поиск пока недоступен. Попробуй обновить через несколько секунд.', True)
        if not self.closed:
            self.schedule()

    def connect_network(self, item):
        if (self.connecting or not self.device or not self.client.wireless_get_enabled()
                or item['ap'] not in self.device.get_access_points()):
            return
        saved = next((connection for connection in (self.device.get_available_connections() or [])
                      if item['ap'].connection_valid(connection)), None)
        if saved:
            self.connecting = True
            self.render()
            self.client.activate_connection_async(saved, self.device, item['ap'].get_path(),
                                                   self.cancellable, self.activated, False)
        elif item['security'] in ('enterprise', 'wep'):
            self.parent.set_status('Для этой сети укажи параметры в расширенном редакторе.')
            self.launch(['nm-connection-editor'])
        elif item['security'] in ('psk', 'sae'):
            self.ask_password(item)
        else:
            self.activate_new(item)

    def ask_password(self, item):
        if self.dialog:
            self.dialog.present()
            return
        dialog = Gtk.Dialog(title='Подключение к Wi-Fi', transient_for=self.parent.window,
                            modal=True, destroy_with_parent=True)
        dialog.set_name('yokkiro-wifi-password')
        dialog.set_resizable(False)
        self.dialog = dialog
        dialog.add_button('Отмена', Gtk.ResponseType.CANCEL)
        connect = dialog.add_button('Подключиться', Gtk.ResponseType.OK)
        connect.set_sensitive(False)
        dialog.set_default_response(Gtk.ResponseType.OK)
        box = dialog.get_content_area()
        box.set_spacing(12)
        box.set_border_width(20)
        box.pack_start(text(NM.utils_ssid_to_utf8(item['ssid'])), False, False, 0)
        entry = Gtk.Entry(visibility=False, activates_default=True)
        entry.set_placeholder_text('Пароль сети')
        entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        entry.connect('changed', lambda widget: connect.set_sensitive(
            password_valid(item['security'], widget.get_text())))
        box.pack_start(entry, False, False, 0)
        show = Gtk.CheckButton(label='Показать пароль')
        show.connect('toggled', lambda widget: entry.set_visibility(widget.get_active()))
        box.pack_start(show, False, False, 0)

        def response(widget, response_id):
            password = entry.get_text() if response_id == Gtk.ResponseType.OK else None
            entry.set_text('')
            widget.destroy()
            self.dialog = None
            if password is not None and not self.closed:
                self.activate_new(item, password)
        dialog.connect('response', response)
        dialog.show_all()
        entry.grab_focus()

    def activate_new(self, item, password=None):
        try:
            connection = new_connection(item['ssid'], item['security'], password)
        except ValueError:
            self.parent.set_status('Проверь формат пароля сети.', True)
            return
        self.connecting = True
        self.render()
        self.client.add_and_activate_connection_async(connection, self.device, item['ap'].get_path(),
                                                       self.cancellable, self.activated, True)

    def activated(self, client, result, created):
        try:
            active = (client.add_and_activate_connection_finish(result) if created
                      else client.activate_connection_finish(result))
            if active.get_state() in (NM.ActiveConnectionState.ACTIVATED,
                                      NM.ActiveConnectionState.DEACTIVATED):
                self.connecting = False
        except GLib.Error:
            self.connecting = False
            if not self.closed:
                self.parent.set_status('Не удалось подключиться. Проверь пароль и доступность сети.', True)
        if not self.closed:
            self.schedule()
