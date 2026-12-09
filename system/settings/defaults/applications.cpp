#include <gio/gdesktopappinfo.h>
#include "applications.h"

#include <QByteArray>
#include <QFileInfo>
#include <QVariantMap>
#include <array>
#include <memory>

namespace {
struct Preference {
    const char *role;
    const char *label;
    const char *type;
    const char *id;
    const char *button;
};

// HTTP and HTTPS are independent MIME defaults. Updating each as one explicit
// preference preserves a user's other scheme and never reports a partial pair.
constexpr std::array<Preference, 4> preferences{{
    {"https", "Secure web links (HTTPS)", "x-scheme-handler/https", "firefox.desktop", "Use Firefox for HTTPS"},
    {"http", "Web links (HTTP)", "x-scheme-handler/http", "firefox.desktop", "Use Firefox for HTTP"},
    {"text", "Plain text files", "text/plain", "org.xfce.mousepad.desktop", "Use Mousepad for text"},
    {"folder", "Folders", "inode/directory", "thunar.desktop", "Use Thunar for folders"},
}};

template <class T> using Owned = std::unique_ptr<T, decltype(&g_object_unref)>;

bool isPackagedEntry(GAppInfo *app, const Preference &pref) {
    if (!app || !G_IS_DESKTOP_APP_INFO(app)) return false;
    const char *id = g_app_info_get_id(app);
    const char *filename = g_desktop_app_info_get_filename(G_DESKTOP_APP_INFO(app));
    if (!id || !filename || QByteArray(id) != pref.id) return false;
    const QString expected = QStringLiteral("/usr/share/applications/") + QString::fromLatin1(pref.id);
    return QFileInfo(QString::fromUtf8(filename)).canonicalFilePath() == expected;
}

Owned<GDesktopAppInfo> packagedChoice(const Preference &pref) {
    // Resolve the ID as desktop programs do, so a user entry shadowing the
    // package cannot be reported or selected as the packaged application.
    Owned<GDesktopAppInfo> app(g_desktop_app_info_new(pref.id), &g_object_unref);
    if (!isPackagedEntry(G_APP_INFO(app.get()), pref)) app.reset();
    return app;
}

QString currentName(GAppInfo *app) {
    if (!app) return QStringLiteral("No default is set");
    const char *display = g_app_info_get_display_name(app);
    if (!display) return QStringLiteral("Another application");
    QString shown;
    for (const auto c : QString::fromUtf8(display).left(128)) {
        if (c.isPrint()) shown += c;
    }
    return shown.trimmed().isEmpty() ? QStringLiteral("Another application") : shown.trimmed();
}
}

DefaultApplications::DefaultApplications(QObject *parent) : QObject(parent) {}

void DefaultApplications::refresh() { update({}); }

void DefaultApplications::update(const QString &message) {
    QVariantList entries;
    for (const auto &pref : preferences) {
        Owned<GAppInfo> current(g_app_info_get_default_for_type(pref.type, false), &g_object_unref);
        const auto choice = packagedChoice(pref);
        entries.append(QVariantMap{
            {"role", pref.role}, {"label", pref.label}, {"button", pref.button},
            {"current", currentName(current.get())}, {"available", bool(choice)},
            {"selected", isPackagedEntry(current.get(), pref)},
        });
    }
    m_entries = entries;
    m_message = message;
    emit changed();
}

void DefaultApplications::useBlossomDefault(const QString &role) {
    for (const auto &pref : preferences) {
        if (role != QLatin1String(pref.role)) continue;
        auto choice = packagedChoice(pref);
        if (!choice) { update(QStringLiteral("The packaged application is unavailable.")); return; }
        GError *error = nullptr;
        const bool saved = g_app_info_set_as_default_for_type(G_APP_INFO(choice.get()), pref.type, &error);
        g_clear_error(&error);
        Owned<GAppInfo> current(g_app_info_get_default_for_type(pref.type, false), &g_object_unref);
        update(saved && isPackagedEntry(current.get(), pref)
               ? QStringLiteral("Default saved for %1.").arg(QString::fromLatin1(pref.label))
               : QStringLiteral("Could not set this default. Check your application preferences."));
        return;
    }
    update(QStringLiteral("Unknown application preference."));
}
