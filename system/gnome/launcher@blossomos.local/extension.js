import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export default class BlossomLauncher extends Extension {
    enable() {
        this._settings = this.getSettings('org.blossomos.launcher');
        Main.wm.addKeybinding('blossom-command-bar', this._settings,
            Meta.KeyBindingFlags.NONE, Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW,
            () => this._launch());
        this._outsideClick = global.stage.connect('captured-event', (_stage, event) => {
            if (![Clutter.EventType.BUTTON_PRESS, Clutter.EventType.TOUCH_BEGIN].includes(event.type()))
                return Clutter.EVENT_PROPAGATE;
            const app = Shell.AppSystem.get_default().lookup_app('org.blossomos.AskBlossom.desktop');
            const bar = app?.get_windows().find(window => window.get_title() === 'Ask Blossom');
            if (!bar) return Clutter.EVENT_PROPAGATE;
            const [x, y] = event.get_coords();
            const button = Main.panel.statusArea['blossom-status'];
            if (button) {
                const [bx, by] = button.get_transformed_position();
                const [bw, bh] = button.get_transformed_size();
                if (x >= bx && x < bx + bw && y >= by && y < by + bh)
                    return Clutter.EVENT_PROPAGATE;
            }
            const rect = bar.get_frame_rect();
            if (x < rect.x || x >= rect.x + rect.width || y < rect.y || y >= rect.y + rect.height)
                this._call('Dismiss');
            return Clutter.EVENT_PROPAGATE;
        });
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
        Main.wm.removeKeybinding('blossom-command-bar');
        this._settings = null;
    }
}
