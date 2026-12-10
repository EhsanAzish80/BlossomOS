import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

// Qualification-only. This extension must never be present in an image/package.
export default class MissingAgentQualification extends Extension {
    enable() {
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 100, () => {
            const agent = Main.componentManager?._allComponents?.polkitAgent;
            if (!agent)
                return GLib.SOURCE_CONTINUE;
            agent.disable();
            console.log('Blossom qualification unregistered the GNOME polkit agent');
            this._timer = 0;
            return GLib.SOURCE_REMOVE;
        });
    }
    disable() {
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
        Main.componentManager?._allComponents?.polkitAgent?.enable();
        console.log('Blossom qualification restored the GNOME polkit agent');
    }
}
