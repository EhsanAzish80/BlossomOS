import Clutter from 'gi://Clutter';
import Shell from 'gi://Shell';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import {indicatorState} from './status.js';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const BUS_NAME = 'org.blossomos.Shell1';
const MESSAGE = 'Blossom approval pending · verify the system-broker header';

export default class BlossomApprovalCue extends Extension {
    enable() {
        this._generation = (this._generation ?? 0) + 1;
        this._until = 0;
        this._busy = false;
        this._owner = null;
        this._button = new PanelMenu.Button(0.0, 'Ask Blossom', true);
        const box = new St.BoxLayout({style_class: 'panel-status-menu-box'});
        box.add_child(new St.Icon({icon_name: 'blossom-symbolic', style_class: 'system-status-icon'}));
        this._statusLabel = new St.Label({y_align: Clutter.ActorAlign.CENTER});
        box.add_child(this._statusLabel);
        this._button.add_child(box);
        this._button.connect('button-press-event', () => {
            this._open();
            return Clutter.EVENT_STOP;
        });
        this._button.connect('key-press-event', (_actor, event) => {
            if ([Clutter.KEY_Return, Clutter.KEY_KP_Enter, Clutter.KEY_space].includes(event.get_key_symbol())) {
                this._open();
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });
        Main.panel.addToStatusArea('blossom-status', this._button, 1, 'left');
        this._sessionChanged = Main.sessionMode.connect('updated', () => this._render());
        this._indicator = new St.Label({
            text: MESSAGE,
            style_class: 'blossom-approval-cue',
            reactive: false,
            can_focus: false,
        });
        this._indicator.hide();
        Main.layoutManager.addTopChrome(this._indicator, {
            affectsStruts: false,
            trackFullscreen: false,
        });
        this._watch = Gio.bus_watch_name(Gio.BusType.SESSION, BUS_NAME,
            Gio.BusNameWatcherFlags.NONE,
            (_bus, _name, owner) => {
                this._owner = owner;
                this._until = 0;
                this._poll();
            },
            () => {
                this._owner = null;
                this._until = 0;
                this._render();
            });
        this._render();
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, () => {
            this._render();
            this._poll();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _render() {
        if (!this._indicator)
            return;
        const monitor = Main.layoutManager.primaryMonitor;
        const live = Boolean(monitor && this._owner && this._until >= Date.now() &&
            !Main.sessionMode.isLocked && !Main.sessionMode.isGreeter);
        const state = indicatorState(live, Main.sessionMode.isLocked || Main.sessionMode.isGreeter);
        this._button.visible = state !== 'locked';
        this._statusLabel.text = state === 'pending' ? '1 approval waiting' : '';
        this._button.accessible_name = state === 'pending' ? 'Blossom: 1 approval waiting' : 'Ask Blossom';
        this._indicator.visible = live;
        if (live) {
            const [, width] = this._indicator.get_preferred_width(-1);
            this._indicator.set_position(
                Math.round(monitor.x + (monitor.width - width) / 2),
                monitor.y + Main.layoutManager.panelBox.height + 6);
        }
    }

    _open() {
        if (Main.sessionMode.isLocked || Main.sessionMode.isGreeter)
            return;
        const app = Gio.DesktopAppInfo.new('org.blossomos.AskBlossom.desktop');
        if (!app)
            return;
        Main.overview.hide();
        const running = Shell.AppSystem.get_default().lookup_app('org.blossomos.AskBlossom.desktop');
        const windows = running?.get_windows() ?? [];
        if (windows.length > 0)
            Main.activateWindow(windows[0]);
        // Reuse the single window owner. It preserves a waiting card and never approves.
        Gio.DBus.session.call('org.blossomos.AskBlossom.Window', '/org/blossomos/AskBlossom',
            'org.blossomos.AskBlossom', 'Activate', null, null, Gio.DBusCallFlags.NONE,
            1000, null, (connection, result) => {
                try { connection.call_finish(result); }
                catch {
                    if (!Main.sessionMode.isLocked && !Main.sessionMode.isGreeter)
                        app.launch([], global.create_app_launch_context(0, -1));
                }
            });
    }

    _poll() {
        if (this._busy || !this._owner || !this._indicator)
            return;
        this._busy = true;
        const generation = this._generation;
        const owner = this._owner;
        Gio.DBus.session.call(owner, '/org/blossomos/Shell1', BUS_NAME,
            'ReadApprovalPending1', new GLib.Variant('(q)', [1]),
            new GLib.VariantType('(t)'), Gio.DBusCallFlags.NO_AUTO_START, 750, null,
            (bus, result) => {
                if (generation !== this._generation)
                    return;
                this._busy = false;
                if (owner !== this._owner)
                    return;
                try {
                    const [until] = bus.call_finish(result).deep_unpack();
                    const now = Date.now();
                    this._until = Number.isSafeInteger(until) &&
                        until >= now && until <= now + 60000 ? until : 0;
                } catch {
                    // Keep only a previously authenticated, still-live deadline.
                    // Name-owner loss or expiry always removes the cue.
                }
                this._render();
            });
    }

    disable() {
        this._generation++;
        if (this._timer)
            GLib.source_remove(this._timer);
        if (this._watch)
            Gio.bus_unwatch_name(this._watch);
        this._timer = 0;
        this._watch = 0;
        this._owner = null;
        this._until = 0;
        if (this._sessionChanged)
            Main.sessionMode.disconnect(this._sessionChanged);
        this._sessionChanged = 0;
        this._button?.destroy();
        this._button = null;
        this._statusLabel = null;
        if (this._indicator) {
            Main.layoutManager.removeChrome(this._indicator);
            this._indicator.destroy();
        }
        this._indicator = null;
    }
}
