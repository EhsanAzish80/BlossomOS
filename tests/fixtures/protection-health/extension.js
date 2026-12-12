import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

// Test fixture only. Never packaged or enabled on Daily.
export default class ProtectionHealthProbe extends Extension {
    enable() {
        Main.overview.hide();
        this._seen = new Set();
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, () => {
            for (const source of Main.messageTray.getSources()) {
                for (const notification of source.notifications) {
                    if (!notification.title.startsWith('Blossom protections are off:'))
                        continue;
                    const visible = Boolean(Main.messageTray._banner?.visible);
                    const key = `${notification.title}:${visible}`;
                    if (!this._seen.has(key)) {
                        this._seen.add(key);
                        console.log('BLOSSOM_HEALTH_PROBE ' + JSON.stringify({
                            title: notification.title, resident: notification.resident,
                            urgency: notification.urgency, visible,
                        }));
                    }
                }
            }
            return GLib.SOURCE_CONTINUE;
        });
    }
    disable() {
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
    }
}
