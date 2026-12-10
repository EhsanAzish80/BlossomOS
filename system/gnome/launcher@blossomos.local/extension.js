import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import St from 'gi://St';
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
            app.launch([], global.create_app_launch_context(0, -1));
        } catch (error) {
            console.error(`Blossom launcher: ${error.message}`);
            Main.notifyError('Could not open Ask Blossom', 'Try opening it from Applications.');
        }
    }

    disable() {
        if (this._sessionChanged)
            Main.sessionMode.disconnect(this._sessionChanged);
        this._sessionChanged = 0;
        this._button?.destroy();
        this._button = null;
    }
}
