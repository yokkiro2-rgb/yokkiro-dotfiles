"""Persist the GTK theme and publish the application color scheme for this session."""
import os
from pathlib import Path
import re

from gi.repository import Gio

SCHEMA = 'org.gnome.desktop.interface'


def theme_name(dark):
    return 'adw-gtk3-dark' if dark else 'adw-gtk3'


def desired_settings(dark):
    return {'gtk-theme': theme_name(dark),
            'color-scheme': 'prefer-dark' if dark else 'prefer-light'}


def replace_keys(text, values, separator, joiner):
    for key, value in values.items():
        pattern = re.compile(r'(?m)^([ \t]*' + re.escape(key) + separator + r')[^\r\n]*')
        text, count = pattern.subn(lambda match: match[1] + value, text)
        if count > 1:
            raise ValueError(f'В настройках GTK повторяется ключ {key}.')
        if not count:
            if text and not text.endswith('\n'):
                text += '\n'
            text += key + joiner + value + '\n'
    return text


def gtk_ini(text, dark):
    section = re.search(r'(?m)^[ \t]*\[Settings\][ \t]*\r?\n', text)
    if not section:
        if re.search(r'(?m)^[ \t]*\[Settings\][ \t]*$', text):
            return gtk_ini(text + '\n', dark)
        text += ('\n' if text and not text.endswith('\n') else '') + '[Settings]\n'
        return gtk_ini(text, dark)
    start = section.end()
    next_section = re.search(r'(?m)^[ \t]*\[[^\]\n]+\]', text[start:])
    end = start + next_section.start() if next_section else len(text)
    values = {'gtk-theme-name': theme_name(dark),
              'gtk-application-prefer-dark-theme': '1' if dark else '0'}
    return text[:start] + replace_keys(text[start:end], values, r'[ \t]*=[ \t]*', '=') + text[end:]


def xsettings_conf(text, dark):
    return replace_keys(text, {'Net/ThemeName': f'"{theme_name(dark)}"'}, r'[ \t]+', ' ')


class SessionSettings:
    def __init__(self, dark):
        self.settings = None
        self.previous = {}
        self.changes = {}
        self.applied = False
        if not os.environ.get('DBUS_SESSION_BUS_ADDRESS'):
            return
        source = Gio.SettingsSchemaSource.get_default()
        schema = source.lookup(SCHEMA, True) if source else None
        if schema is None:
            return  # settings.ini still covers GTK apps without a session schema.
        self.settings = Gio.Settings.new_full(schema, None, None)
        for key, value in desired_settings(dark).items():
            if schema.has_key(key) and self.settings.get_string(key) != value:
                if not self.settings.is_writable(key):
                    raise RuntimeError(f'Системная настройка {key} защищена от изменений.')
                self.previous[key] = self.settings.get_user_value(key)
                self.changes[key] = value

    def apply(self):
        if not self.changes:
            return
        self.settings.delay()
        for key, value in self.changes.items():
            if not self.settings.set_string(key, value):
                self.settings.revert()
                raise RuntimeError(f'Не удалось сохранить системную настройку {key}.')
        self.settings.apply()
        self.applied = True
        Gio.Settings.sync()

    def rollback(self):
        if not self.applied:
            return
        for key, previous in self.previous.items():
            if previous is None:
                self.settings.reset(key)
            else:
                self.settings.set_value(key, previous)
        self.settings.apply()
        Gio.Settings.sync()
