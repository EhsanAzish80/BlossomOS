#!/usr/bin/python3
"""Experimental local software installer; root-held plans require fresh polkit auth."""
import json
import os
from pathlib import Path
import sys
import threading
import time
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gio, GLib, Gtk
from install_plan import Refused, package_name
from root_backend import Backend, BackendError
from software_suggestions import arguments, discover, model_advice


class Installer(Adw.Application):
    def __init__(self, initial):
        super().__init__(application_id='org.blossomos.AppInstaller', flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.initial = initial
        self.removing = len(sys.argv) > 1 and sys.argv[1] == "--remove-request"
        self.plan = None
        self.busy = False
        self.started = False
        self.completed = False
        self.search_generation = 0
        self.cancel = None
        self.connect('activate', self.activate)
        self.connect('command-line', self.command_line)

    def activate(self, _app):
        if hasattr(self, "window"):
            self.window.present()
            return
        self.window = Adw.ApplicationWindow(application=self, title='Manage apps', default_width=640, default_height=550)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin_top=20, margin_bottom=20, margin_start=24, margin_end=24)
        self.window.set_content(content)
        self.heading = Gtk.Label(label='Manage apps', xalign=0, css_classes=['title-1'])
        content.append(self.heading)
        content.append(Gtk.Label(label='Experimental preview · official repository packages only', xalign=0, wrap=True))
        self.entry = Gtk.Entry(placeholder_text='An app, such as calculator, or a package name', max_length=256, text=self.initial)
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], ['App or package name'])
        self.entry.connect('activate', lambda *_: self.prepare())
        self.entry.connect('changed', lambda *_: self.invalidate())
        content.append(self.entry)
        self.status = Gtk.Label(label='Review the packages before installing. Your administrator password is checked by Linux, not Blossom.', wrap=True, xalign=0, selectable=True)
        content.append(self.status)
        self.choices = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.choice_scroll = Gtk.ScrolledWindow(min_content_height=200, max_content_height=260, propagate_natural_height=True, visible=False, child=self.choices)
        content.append(self.choice_scroll)
        self.advice = Gtk.Label(wrap=True, xalign=0, selectable=True, visible=False)
        content.append(self.advice)
        self.review = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.review.update_property([Gtk.AccessibleProperty.LABEL], ['Complete package installation preview'])
        self.preview_scroll = Gtk.ScrolledWindow(vexpand=True, min_content_height=200, child=self.review, visible=False)
        content.append(self.preview_scroll)
        content.append(Gtk.Label(label='Software changes are system-wide. Signed packages can run administrator installation and removal scripts. Only your app request and the displayed public package metadata may be sent to the local model for suggestions. The model cannot change the computer.', wrap=True, xalign=0))
        buttons = Gtk.Box(spacing=12)
        self.review_button = Gtk.Button(label='Find apps')
        self.review_button.connect('clicked', lambda *_: self.prepare())
        self.install_button = Gtk.Button(label='Install', sensitive=False, visible=False, css_classes=['suggested-action'])
        self.install_button.connect('clicked', lambda *_: self.install())
        self.cancel_button = Gtk.Button(label='Cancel')
        self.cancel_button.connect('clicked', lambda *_: self.cancel_or_close())
        buttons.append(self.review_button); buttons.append(self.install_button); buttons.append(self.cancel_button)
        self.open_button = Gtk.Button(label='Open app', visible=False)
        self.open_button.connect('clicked', lambda *_: self.open_app())
        buttons.append(self.open_button)
        content.append(buttons)
        self.window.connect('close-request', self.close_requested)
        self.window.present()

    def command_line(self, _app, command):
        args = command.get_arguments()[1:]
        try:
            requested = arguments(args)
        except Refused:
            return 2
        self.activate(self)
        if requested:
            if self.busy:
                self.status.set_text('Finish or cancel the current installation before reviewing another request.')
                return 1
            self.removing = bool(args and args[0] == '--remove-request')
            self.heading.set_text('Remove an app' if self.removing else 'Install an app')
            self.entry.set_text(requested)
            self.prepare()
        return 0

    def invalidate(self):
        if not self.busy:
            if not self.completed and self.plan is not None and hasattr(self.plan, "abort"):
                self.plan.abort()
            self.search_generation += 1
            self.completed = False
            self.cancel_button.set_label('Cancel')
            self.entry.set_sensitive(True)
            self.review_button.set_sensitive(True)
            self.review_button.set_visible(True)
            self.plan = None
            self.clear_choices()
            self.choice_scroll.set_visible(False)
            self.preview_scroll.set_visible(False)
            self.install_button.set_visible(False)
            self.advice.set_visible(False)
            self.install_button.set_sensitive(False)
            self.review.get_buffer().set_text('')
            self.open_button.set_visible(False)

    def worker(self, task, done):
        if self.busy:
            return
        self.busy = True
        self.cancel = Gio.Cancellable()
        self.entry.set_sensitive(False)
        self.review_button.set_sensitive(False)
        self.install_button.set_sensitive(False)
        def run():
            try:
                result = task(Backend(self.cancel))
                GLib.idle_add(self.finish, done, result, None)
            except Exception as error:
                GLib.idle_add(self.finish, done, None, error)
        threading.Thread(target=run, daemon=True).start()

    def finish(self, done, result, error):
        self.busy = False
        self.entry.set_sensitive(True)
        self.review_button.set_sensitive(True)
        self.cancel = None
        if error:
            message = str(error) if isinstance(error, (Refused, BackendError)) else 'Linux could not complete this step. Authentication, network or package-manager availability may be the cause.'
            if self.started and (not isinstance(error, BackendError) or error.started):
                message += ' Installation may have partly completed. Check installed apps before retrying.'
            self.status.set_text(message)
            self.record('not_verified', error.code if isinstance(error, BackendError) else None)
            self.plan = None
        else:
            done(result)
        return GLib.SOURCE_REMOVE

    def clear_choices(self):
        child = self.choices.get_first_child()
        while child:
            following = child.get_next_sibling()
            self.choices.remove(child)
            child = following

    def prepare(self):
        if self.busy:
            return
        query = self.entry.get_text()
        self.invalidate()
        self.started = False
        self.status.set_text('Looking for matching apps in the local official repository catalogue…')
        self.worker(lambda _backend: discover(query, self.removing), lambda choices: self.show_choices(query, choices))

    def show_choices(self, query, choices):
        if not choices:
            self.status.set_text('No matching installed app was found. Try its app name, such as calculator. Nothing was removed.' if self.removing else 'No matching app was found in the official repositories. Try a shorter app name, such as calculator. Nothing was installed.')
            return
        exact = next((c for c in choices if c.name == query.strip() and (c.installed if self.removing else not c.installed)), None)
        if exact:
            self.prepare_exact(exact.name)
            return
        self.choice_scroll.set_visible(True)
        self.status.set_text('Choose an installed app below to review its removal. Nothing has been removed.' if self.removing else 'Choose an app below to review its exact packages and dependencies. Nothing has been installed.')
        for choice in choices:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            row.append(Gtk.Label(label=f'{choice.name} · {choice.repository} · {choice.version}', xalign=0, wrap=True, selectable=True))
            row.append(Gtk.Label(label=choice.description, xalign=0, wrap=True))
            button = Gtk.Button(label=('Remove ' + choice.name) if self.removing else ('Already installed' if choice.installed else 'Review ' + choice.name), sensitive=self.removing or not choice.installed)
            button.connect('clicked', lambda _b, name=choice.name: self.prepare_exact(name))
            row.append(button)
            self.choices.append(row)
        generation = self.search_generation
        self.advice.set_text('Local model suggestion is optional. You can choose an app now.')
        self.advice.set_visible(True)
        def advise():
            try:
                message = model_advice(query, choices)
            except Exception:
                message = None
            GLib.idle_add(self.show_advice, generation, message)
        threading.Thread(target=advise, daemon=True).start()

    def show_advice(self, generation, message):
        if generation == self.search_generation and not self.busy and not self.completed and self.plan is None:
            self.advice.set_text('Local model suggestion: ' + message if message else 'Choose from the verified repository matches above. No model recommendation is available.')
        return GLib.SOURCE_REMOVE

    def prepare_exact(self, name):
        if self.busy:
            return
        name = package_name(name)
        self.invalidate()
        self.status.set_text('Checking the selected app and its complete package plan…')
        self.worker(lambda backend: backend.prepare(name, "remove" if self.removing else "install"), self.show_plan)

    def show_plan(self, plan):
        self.plan = plan
        self.preview_scroll.set_visible(True)
        self.install_button.set_visible(True)
        self.install_button.set_label('Remove app' if self.removing else 'Install')
        lines = [f'{"Remove" if self.removing else "Install"} {plan.requested}', f'{len(plan.packages)} package(s)',
                 f'Download: {plan.download_bytes / 1024**2:.1f} MiB',
                 f'Installed package size: {plan.installed_bytes / 1024**2:.1f} MiB', '',
                 *[f'{p.name}\n  Version: {p.version}\n  Repository: {p.repository}\n  Architecture: {p.architecture}' for p in plan.packages]]
        self.review.get_buffer().set_text('\n'.join(lines))
        self.status.set_text('Remove the app listed below? No dependencies will be automatically removed. Required apps and system components are refused. Linux will ask for administrator authorization. This preview expires after two minutes.' if self.removing else 'Install this app and the listed dependencies? Linux will ask for administrator authorization. The preview expires after two minutes.')
        self.install_button.set_sensitive(True)
        self.record('previewed')

    def install(self):
        if not self.plan or self.busy:
            return
        plan = self.plan
        try:
            plan.require_current(plan)
        except Refused as error:
            self.plan = None
            self.install_button.set_sensitive(False)
            self.status.set_text(str(error)); return
        self.started = True
        self.status.set_text('Rechecking the plan, then asking Linux for permission…')
        self.worker(lambda backend: backend.install(plan), self.verified)

    def verified(self, _result):
        self.status.set_text(f'{self.plan.requested} is removed. Package absence and the remaining installed inventory were verified.' if self.removing else f'{self.plan.requested} is installed. The listed package versions were verified.')
        self.record('verified')
        self.started = False
        self.completed = True
        self.search_generation += 1
        self.cancel_button.set_label('Done')
        self.install_button.set_visible(False)
        self.entry.set_sensitive(False)
        self.review_button.set_visible(False)
        self.open_button.set_visible(not self.removing and self.desktop_app() is not None)

    def desktop_app(self):
        # Closed, system desktop IDs only. No model-provided command or path.
        known = {'chromium': 'chromium.desktop', 'firefox': 'firefox.desktop', 'gnome-calculator': 'org.gnome.Calculator.desktop'}
        if not self.plan or self.plan.requested not in known:
            return None
        p = Path('/usr/share/applications') / known[self.plan.requested]
        try:
            st = p.lstat()
            if not p.is_symlink() and st.st_uid == 0 and not st.st_mode & 0o022:
                return Gio.DesktopAppInfo.new_from_filename(str(p))
        except OSError:
            pass
        return None

    def open_app(self):
        app = self.desktop_app()
        if app:
            app.launch([], None)

    def record(self, outcome, reason=None):
        # Diagnostic user history only. The root service owns the authoritative
        # transaction journal. Never store requests, provider messages or secrets.
        try:
            path = Path.home() / '.local/state/blossom-app-installer'
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            event = {'time': int(time.time()), 'outcome': outcome, 'reason_code': reason,
                     'preview_digest': self.plan.digest if self.plan else None}
            with (path / 'attempts.jsonl').open('a') as stream:
                stream.write(json.dumps(event, sort_keys=True) + '\n')
        except OSError:
            pass

    def cancel_or_close(self):
        if self.busy:
            self.cancel.cancel()
            self.status.set_text('Cancellation requested. Waiting for Linux to report the outcome…')
        else:
            self.window.close()

    def close_requested(self, _window):
        if self.busy:
            self.cancel_or_close()
            return True
        if not self.completed and self.plan is not None and hasattr(self.plan, "abort"):
            self.plan.abort()
        return False


if __name__ == '__main__':
    if os.geteuid() == 0:
        raise SystemExit('Run this interface as a normal desktop user.')
    initial = arguments(sys.argv[1:])
    raise SystemExit(Installer(initial).run(sys.argv))
