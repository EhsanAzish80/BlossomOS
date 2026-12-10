import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import St from 'gi://St';
import Shell from 'gi://Shell';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';

export default class BlossomLauncher extends Extension {
    enable() {
        this._button = new PanelMenu.Button(0.0, 'Ask Blossom', true);
        this._button.accessible_name = 'Ask Blossom';
        this._button.add_child(new St.Icon({
            icon_name: 'blossom-symbolic', style_class: 'system-status-icon',
        }));
        this._button.connect('button-press-event', () => {
            this._launch();
            return Clutter.EVENT_STOP;
        });
        this._button.connect('key-press-event', (_actor, event) => {
            if ([Clutter.KEY_Return, Clutter.KEY_KP_Enter, Clutter.KEY_space]
                .includes(event.get_key_symbol())) {
                this._launch();
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });
        Main.panel.addToStatusArea('blossom-launcher', this._button, 1, 'left');
        this._sessionChanged = Main.sessionMode.connect('updated', () => this._sync());
        this._sync();
        this._outsideClick = global.stage.connect('captured-event', (_stage, event) => {
            if (![Clutter.EventType.BUTTON_PRESS, Clutter.EventType.TOUCH_BEGIN].includes(event.type()))
                return Clutter.EVENT_PROPAGATE;
            const app = Shell.AppSystem.get_default().lookup_app('org.blossomos.AskBlossom.desktop');
            const bar = app?.get_windows().find(window => window.get_title() === 'Ask Blossom');
            if (!bar) return Clutter.EVENT_PROPAGATE;
            const [x, y] = event.get_coords();
            const [bx, by] = this._button.get_transformed_position();
            const [bw, bh] = this._button.get_transformed_size();
            // Clicking Blossom itself activates the current bar instead.
            if (x >= bx && x < bx + bw && y >= by && y < by + bh)
                return Clutter.EVENT_PROPAGATE;
            const rect = bar.get_frame_rect();
            if (x < rect.x || x >= rect.x + rect.width || y < rect.y || y >= rect.y + rect.height)
                this._call('Dismiss');
            return Clutter.EVENT_PROPAGATE;
        });
    }

    _sync() {
        this._button.visible = !Main.sessionMode.isLocked && !Main.sessionMode.isGreeter;
    }

    _launch() {
        if (Main.sessionMode.isLocked || Main.sessionMode.isGreeter)
            return;
        try {
            const app = Gio.DesktopAppInfo.new('org.blossomos.AskBlossom.desktop');
            if (!app)
                throw new Error('Ask Blossom is not installed');
            Main.overview.hide();
            const running = Shell.AppSystem.get_default().lookup_app('org.blossomos.AskBlossom.desktop');
            const windows = running?.get_windows() ?? [];
            if (windows.length > 0)
                Main.activateWindow(windows[0]);
            // Activate the single UI owner too, including when its bar is hidden.
            this._call('Activate', () => app.launch([], global.create_app_launch_context(0, -1)));
        } catch (error) {
            console.error(`Blossom launcher: ${error.message}`);
            Main.notifyError('Could not open Ask Blossom', 'Try opening it from Applications.');
        }
    }

    _call(method, fallback = null) {
        Gio.DBus.session.call('org.blossomos.AskBlossom.Window', '/org/blossomos/AskBlossom',
            'org.blossomos.AskBlossom', method, null, null, Gio.DBusCallFlags.NONE,
            1000, null, (connection, result) => {
                try { connection.call_finish(result); }
                catch (error) { if (fallback) fallback(); }
            });
    }

    disable() {
        if (this._outsideClick)
            global.stage.disconnect(this._outsideClick);
        this._outsideClick = 0;
        if (this._sessionChanged)
            Main.sessionMode.disconnect(this._sessionChanged);
        this._sessionChanged = 0;
        this._button?.destroy();
        this._button = null;
    }
}
