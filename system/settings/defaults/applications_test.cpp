#include "applications.h"

#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QTemporaryDir>
#include <cstdio>

namespace {
bool write(const QString &path, const QByteArray &bytes) {
    QFile file(path);
    return file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size();
}
QByteArray read(const QString &path) {
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray();
}
QVariantMap row(const DefaultApplications &prefs, const QString &role) {
    for (const auto &item : prefs.entries())
        if (item.toMap().value("role").toString() == role) return item.toMap();
    return {};
}
}

int main(int argc, char **argv) {
    // New private XDG directories for this process only. No launch occurs.
    QTemporaryDir temp;
    if (!temp.isValid()) return 1;
    const QString config = temp.filePath("config"), data = temp.filePath("data");
    const auto appDir = data + "/applications";
    if (!QDir().mkpath(config) || !QDir().mkpath(appDir)) return 1;
    qputenv("XDG_CONFIG_HOME", config.toUtf8());
    qputenv("XDG_DATA_HOME", data.toUtf8());
    qputenv("XDG_CURRENT_DESKTOP", "Blossom");
    const QByteArray entry("[Desktop Entry]\nType=Application\nName=Fixture choice\nExec=/usr/bin/true %U\n"
                           "MimeType=text/plain;x-scheme-handler/http;x-scheme-handler/https;inode/directory;\n");
    if (!write(appDir + "/fixture.desktop", entry)) return 1;
    const QString mime = config + "/mimeapps.list";
    const QByteArray initial("[Default Applications]\ntext/plain=fixture.desktop;\n"
                             "x-scheme-handler/https=fixture.desktop;\nx-scheme-handler/http=fixture.desktop;\n"
                             "inode/directory=fixture.desktop;\napplication/pdf=fixture.desktop;\n");
    if (!write(mime, initial)) return 1;
    const bool shadow = argc == 2 && QByteArray(argv[1]) == "--shadow";
    if (shadow && !write(appDir + "/firefox.desktop", entry)) return 1;
    QCoreApplication app(argc, argv);
    DefaultApplications prefs;
    prefs.refresh();
    if (prefs.entries().size() != 4 || read(mime) != initial) return 2;
    prefs.useBlossomDefault("/usr/bin/true");
    if (!prefs.message().startsWith("Unknown") || read(mime) != initial) return 3;
    if (shadow) {
        if (row(prefs, "https").value("available").toBool()) return 4;
        prefs.useBlossomDefault("https");
        if (!prefs.message().contains("unavailable") || read(mime) != initial) return 5;
        std::puts("Shadowed Firefox ID refused without changing MIME preferences.");
        return 0;
    }
    for (const auto &key : {"text", "https", "http", "folder"}) {
        if (row(prefs,key).value("current").toString() != "Fixture choice") return 6;
        if (!row(prefs,key).value("available").toBool()) return 7;
        prefs.useBlossomDefault(key);
        if (!row(prefs,key).value("selected").toBool() || !prefs.message().startsWith("Default saved")) return 8;
        if (!read(mime).contains("application/pdf=fixture.desktop")) return 9;
    }
    DefaultApplications fresh;
    fresh.refresh();
    for (const auto &item : fresh.entries())
        if (!item.toMap().value("selected").toBool()) return 10;
    std::puts("Four packaged MIME defaults verified, unrelated associations preserved and fresh view restored.");
    return 0;
}
