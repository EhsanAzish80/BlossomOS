// Root-only closed libalpm transaction worker. No shell and no caller paths.
#include "protected_packages.h"
#include <alpm.h>
#include <alpm_list.h>
#include <QCoreApplication>
#include <QCryptographicHash>
#include <QFile>
#include <QMap>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QProcessEnvironment>
#include <QRegularExpression>
#include <algorithm>
#include <chrono>
#include <csignal>
#include <cstdarg>
#include <cstdio>
#include <iostream>
#include <poll.h>
#include <pwd.h>
#include <stdexcept>
#include <sys/stat.h>
#include <sys/prctl.h>
#include <linux/securebits.h>
#include <unistd.h>

static constexpr int LeaseMs = 120000;
static void nativeLog(void *, alpm_loglevel_t level, const char *format, va_list args) {
    if (level & (ALPM_LOG_ERROR | ALPM_LOG_WARNING)) vfprintf(stderr, format, args);
}
static bool questionSeen = false;
static volatile sig_atomic_t stopping = 0;
static void stopSignal(int) { stopping = 1; }
static void question(void *, alpm_question_t *q) {
    questionSeen = true;
    q->any.answer = 0;
    if (q->type == ALPM_QUESTION_SELECT_PROVIDER) q->select_provider.use_index = -1;
}
static void refuse(const char *code) { throw std::runtime_error(code); }
static QByteArray run(const QStringList &args, const QString &binary = "/usr/bin/pacman-conf") {
    QProcess process;
    QProcessEnvironment env;
    env.insert("PATH", "/usr/bin"); env.insert("LANG", "C.UTF-8"); env.insert("HOME", "/root");
    process.setProcessEnvironment(env);
    process.start(binary, args, QIODevice::ReadOnly);
    if (!process.waitForStarted(3000) || !process.waitForFinished(10000)) {
        process.kill(); process.waitForFinished(); refuse("native_query_unavailable");
    }
    const auto out = process.readAllStandardOutput();
    if (process.exitCode() != 0 || out.size() > 4 * 1024 * 1024) refuse("native_query_failed");
    return out;
}
static QByteArray hash(const QByteArray &bytes) { return QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex(); }
static QByteArray fileHash(const QString &path) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly)) refuse("repository_unavailable");
    QCryptographicHash digest(QCryptographicHash::Sha256);
    if (!digest.addData(&file)) refuse("repository_unavailable");
    return digest.result().toHex();
}
static QString field(const char *value, int limit = 160) {
    if (!value) refuse("invalid_package_metadata");
    const auto bytes = QByteArray(value);
    if (bytes.isEmpty() || bytes.size() > limit) refuse("invalid_package_metadata");
    for (const auto c : bytes) if (static_cast<unsigned char>(c) < 33 || static_cast<unsigned char>(c) > 126) refuse("invalid_package_metadata");
    return QString::fromLatin1(bytes);
}
static bool nameValid(const QString &name) {
    return QRegularExpression("^[a-z0-9][a-z0-9@+_.-]{0,63}$").match(name).hasMatch();
}
static void output(const QJsonObject &object) {
    std::cout << QJsonDocument(object).toJson(QJsonDocument::Compact).constData() << std::endl;
}
struct Transaction {
    alpm_handle_t *handle = nullptr;
    bool opened = false;
    ~Transaction() { if (handle) { if (opened) alpm_trans_release(handle); alpm_release(handle); } }
};
static QMap<QString, QString> inventory() {
    QMap<QString, QString> result;
    for (const auto &line : run({"-Q"}, "/usr/bin/pacman").split('\n')) {
        if (line.isEmpty()) continue;
        const auto i = line.indexOf(' ');
        if (i <= 0) refuse("inventory_unavailable");
        result.insert(QString::fromLatin1(line.left(i)), QString::fromLatin1(line.mid(i + 1)));
    }
    return result;
}
int main(int argc, char **argv) {
    QCoreApplication app(argc, argv);
    std::signal(SIGTERM, stopSignal);
    std::signal(SIGINT, stopSignal);
    bool started = false;
    try {
        const bool removing = argc == 3 && QByteArray(argv[1]) == "--remove";
        if (geteuid() != 0 || (!removing && argc != 2)) refuse("invalid_request");
        const QString requested = QString::fromLatin1(argv[removing ? 2 : 1]);
        if (!nameValid(requested)) refuse("invalid_request");
        const auto protectedBytes=readProtectedPackages();
        const auto protectedBase=parseProtectedPackages(protectedBytes);
        if (removing)refuseProtectedRemoval(requested,protectedBase);
        // Bound host-write and downloader capabilities come from systemd.
        // Clear ambient/keep-caps so the downloader's UID
        // transition clears effective/permitted capabilities. NoNewPrivileges stays on.
        if (prctl(PR_SET_SECUREBITS, 0, 0, 0, 0) < 0 ||
            prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL, 0, 0, 0) < 0)
            refuse("download_sandbox_unavailable");
        umask(0022); // Native pacman metadata is public; root audit stays 0700/0600.

        const auto effectiveConfig = run({});
        // Only the standard root/database/cache are supported in this version.
        if (run({"RootDir"}).trimmed() != "/" || run({"DBPath"}).trimmed() != "/var/lib/pacman/") refuse("unsupported_pacman_layout");
        const auto architecture = run({"Architecture"}).trimmed();
        if (architecture != "aarch64" && architecture != "x86_64") refuse("unsupported_architecture");
        const auto *downloadUser = getpwnam("alpm");
        if (!downloadUser || downloadUser->pw_uid == 0) refuse("download_sandbox_unavailable");
        Transaction tx;
        alpm_errno_t error;
        tx.handle = alpm_initialize("/", "/var/lib/pacman/", &error);
        if (!tx.handle) refuse("package_manager_unavailable");
        alpm_option_set_logcb(tx.handle, nativeLog, nullptr);
        const int signaturePolicy = ALPM_SIG_PACKAGE | ALPM_SIG_DATABASE | ALPM_SIG_DATABASE_OPTIONAL;
        if (alpm_option_add_architecture(tx.handle, architecture.constData()) < 0 ||
            alpm_option_add_cachedir(tx.handle, "/var/cache/pacman/pkg/") < 0 ||
            alpm_option_set_gpgdir(tx.handle, "/etc/pacman.d/gnupg/") < 0 ||
            alpm_option_set_sandboxuser(tx.handle, "alpm") < 0 ||
            alpm_option_set_default_siglevel(tx.handle, signaturePolicy) < 0 ||
            alpm_option_set_checkspace(tx.handle, 1) < 0 ||
            alpm_option_set_questioncb(tx.handle, question, nullptr) < 0 ||
            alpm_option_set_logfile(tx.handle, "/var/log/pacman.log") < 0 ||
            alpm_option_add_hookdir(tx.handle, "/usr/share/libalpm/hooks/") < 0 ||
            alpm_option_add_hookdir(tx.handle, "/etc/pacman.d/hooks/") < 0) refuse("native_setup_failed");
        // Preserve the owner's package exclusions. A request never overrides them.
        for (const auto &key : {"IgnorePkg", "IgnoreGroup"}) {
            QProcess query; query.start("/usr/bin/pacman-conf", {key}); query.waitForFinished(3000);
            if (query.exitCode() == 0) {
                for (const auto &entry : QString::fromUtf8(query.readAllStandardOutput()).split(QRegularExpression("\\s+"), Qt::SkipEmptyParts)) {
                    if (key == QString("IgnorePkg")) alpm_option_add_ignorepkg(tx.handle, entry.toUtf8().constData());
                    else alpm_option_add_ignoregroup(tx.handle, entry.toUtf8().constData());
                }
            }
        }
        const auto configured = run({"--repo-list"}).split('\n');
        QMap<QString, QByteArray> databases;
        for (const auto &repo : {QByteArray("core"), QByteArray("extra"), QByteArray("multilib")}) {
            if (!configured.contains(repo)) continue;
            auto *db = alpm_register_syncdb(tx.handle, repo.constData(), signaturePolicy);
            if (!db) refuse("repository_unavailable");
            const auto servers = run({"-r", QString::fromLatin1(repo), "Server"}).split('\n');
            for (auto server : servers) {
                server = server.trimmed(); if (server.isEmpty()) continue;
                server.replace("$repo", repo); server.replace("$arch", architecture);
                if (!(server.startsWith("https://") || server.startsWith("http://")) || alpm_db_add_server(db, server.constData()) < 0) refuse("invalid_repository_server");
            }
            databases.insert(QString::fromLatin1(repo), fileHash("/var/lib/pacman/sync/" + QString::fromLatin1(repo) + ".db"));
        }
        if (databases.isEmpty()) refuse("repository_unavailable");
        if (alpm_trans_init(tx.handle, ALPM_TRANS_FLAG_NEEDED) < 0) refuse("package_manager_busy");
        tx.opened = true;
        const auto before = inventory();
        if (!removing && before.contains(requested)) refuse("already_installed");
        if (removing && !before.contains(requested)) refuse("not_installed");
        if (removing && requested.startsWith("blossom-")) refuse("protected_package");
        alpm_pkg_t *target = nullptr;
        for (auto *i = alpm_get_syncdbs(tx.handle); i; i = i->next) {
            auto *candidate = alpm_db_get_pkg(static_cast<alpm_db_t *>(i->data), requested.toLatin1().constData());
            if (candidate) { if (target) refuse("ambiguous_package"); target = candidate; }
        }
        if (!target) refuse("package_not_found");
        alpm_list_t *problems = nullptr;
        if (removing) {
            static const QStringList protectedApps{"gnome-shell","gnome-session","gnome-settings-daemon","gdm","mutter",
                "networkmanager","polkit","dbus-broker","sudo","openssh","python"};
            if (requested.startsWith("blossom-") || protectedApps.contains(requested) ||
                QByteArray(alpm_db_get_name(alpm_pkg_get_db(target))) == "core") refuse("protected_package");
            auto *local = alpm_db_get_pkg(alpm_get_localdb(tx.handle), requested.toLatin1().constData());
            bool desktopApp = false;
            const auto *files = alpm_pkg_get_files(local);
            for (size_t n = 0; n < files->count; ++n) {
                const QByteArray file(files->files[n].name);
                if (file.startsWith("usr/share/applications/") && file.endsWith(".desktop")) desktopApp = true;
            }
            if (!desktopApp) refuse("not_desktop_app");
            // No cascading, recursive removal, dependency bypass or purge flags.
            if (alpm_remove_pkg(tx.handle, local) < 0 || alpm_trans_prepare(tx.handle, &problems) < 0 || questionSeen)
                refuse("required_by_other_packages");
            if (alpm_trans_get_add(tx.handle) || alpm_list_count(alpm_trans_get_remove(tx.handle)) != 1)
                refuse("unexpected_removal_plan");
        } else {
            if (alpm_add_pkg(tx.handle, target) < 0 || alpm_trans_prepare(tx.handle, &problems) < 0 || questionSeen) refuse("transaction_refused");
            if (alpm_trans_get_remove(tx.handle)) refuse("removals_not_supported");
        }
        QList<QJsonObject> sorted;
        qint64 download = 0, installed = 0;
        for (auto *i = removing ? alpm_trans_get_remove(tx.handle) : alpm_trans_get_add(tx.handle); i; i = i->next) {
            if (sorted.size() >= 64) refuse("plan_too_large");
            auto *pkg = static_cast<alpm_pkg_t *>(i->data);
            const auto name = field(alpm_pkg_get_name(pkg), 64);
            const auto repo = removing ? QString("installed") : field(alpm_db_get_name(alpm_pkg_get_db(pkg)), 16);
            const auto sha = removing ? QString::fromLatin1(hash(run({"-Qi", "--", requested}, "/usr/bin/pacman"))) : field(alpm_pkg_get_sha256sum(pkg), 64);
            const auto arch = field(alpm_pkg_get_arch(pkg), 16);
            if (!nameValid(name) || (!removing && before.contains(name))) refuse("upgrades_not_supported");
            if ((!removing && !databases.contains(repo)) || (arch != architecture && arch != "any") || !QRegularExpression("^[0-9a-f]{64}$").match(sha).hasMatch()) refuse("invalid_package_metadata");
            const qint64 size = removing ? 0 : alpm_pkg_get_size(pkg), isize = alpm_pkg_get_isize(pkg);
            if (size < 0 || isize < 0 || size > 2LL * 1024 * 1024 * 1024 || isize > 8LL * 1024 * 1024 * 1024) refuse("plan_too_large");
            download += size; installed += isize;
            sorted.append(QJsonObject{{"name", name}, {"version", field(alpm_pkg_get_version(pkg))}, {"architecture", arch}, {"repository", repo}, {"sha256", sha}, {"download_bytes", size}, {"installed_bytes", isize}});
        }
        if (sorted.isEmpty() || download > 2LL * 1024 * 1024 * 1024 || installed > 8LL * 1024 * 1024 * 1024) refuse("plan_too_large");
        std::sort(sorted.begin(), sorted.end(), [](const auto &a, const auto &b) { return a["name"].toString() < b["name"].toString(); });
        QJsonArray packages;
        for (const auto &p : sorted) packages.append(p);
        QJsonObject repos; for (auto i = databases.cbegin(); i != databases.cend(); ++i) repos.insert(i.key(), QString::fromLatin1(i.value()));
        const auto beforeBytes = run({"-Q"}, "/usr/bin/pacman");
        if (run({}) != effectiveConfig || readProtectedPackages()!=protectedBytes) refuse("configuration_changed");
        QJsonObject plan{{"version", 1}, {"requested", requested}, {"packages", packages}, {"download_bytes", download}, {"installed_bytes", installed},
                         {"config_sha256", QString::fromLatin1(hash(effectiveConfig + "\nprotected-packages-sha256=" + hash(protectedBytes)))}, {"repository_digests", repos}, {"installed_snapshot_sha256", QString::fromLatin1(hash(beforeBytes))}};
        if (removing) { plan["version"] = 2; plan["operation"] = "remove"; }
        const auto digest = hash(QJsonDocument(plan).toJson(QJsonDocument::Compact));
        output(QJsonObject{{"status", "prepared"}, {"plan", plan}, {"digest", QString::fromLatin1(digest)}, {"lease_ms", LeaseMs}});
        const auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(LeaseMs);
        pollfd input{STDIN_FILENO, POLLIN, 0};
        if (poll(&input, 1, LeaseMs) <= 0 || !(input.revents & POLLIN)) refuse("expired");
        QByteArray instruction;
        char c;
        while (instruction.size() < 80 && read(STDIN_FILENO, &c, 1) == 1) { if (c == '\n') break; instruction.append(c); }
        if (stopping) refuse("cancelled");
        if (instruction != "COMMIT " + digest) refuse("cancelled");
        if (std::chrono::steady_clock::now() >= deadline) refuse("expired");
        if (run({}) != effectiveConfig || readProtectedPackages()!=protectedBytes) refuse("configuration_changed");
        if (run({"-Q"}, "/usr/bin/pacman") != beforeBytes) refuse("system_state_changed");
        for (auto i = databases.cbegin(); i != databases.cend(); ++i) if (fileHash("/var/lib/pacman/sync/" + i.key() + ".db") != i.value()) refuse("repository_changed");
        started = true;
        problems = nullptr;
        if (alpm_trans_commit(tx.handle, &problems) < 0) {
            output(QJsonObject{{"status", "failed"}, {"started", true}, {"reason", "transaction_failed"}, {"native_code", int(alpm_errno(tx.handle))}});
            return 1;
        }
        auto expected = before;
        QStringList verifyArgs{"-Qk", "--"};
        for (const auto &p : sorted) {
            if (removing) expected.remove(p["name"].toString());
            else expected.insert(p["name"].toString(), p["version"].toString());
            verifyArgs << p["name"].toString();
        }
        if (inventory() != expected) refuse("verification_failed");
        if (!removing) run(verifyArgs, "/usr/bin/pacman");
        output(QJsonObject{{"status", "verified"}, {"started", true}, {"digest", QString::fromLatin1(digest)}});
        return 0;
    } catch (const std::exception &e) {
        output(QJsonObject{{"status", "failed"}, {"started", started}, {"reason", QString::fromLatin1(e.what())}});
        return 1;
    }
}
