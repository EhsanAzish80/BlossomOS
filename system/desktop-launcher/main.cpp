#include <QDir>
#include <QMap>

#include <QStandardPaths>
#include <QCoreApplication>
#include <QDBusConnection>
#include <QDebug>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QObject>
#include <QProcess>
#include <QRegularExpression>
#include <QSaveFile>
#include <QStringList>
#include <QUuid>

class DesktopLauncher final : public QObject {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.blossomos.Desktop1")

public slots:
    QByteArray QuickStatus1() const { return quickStatus(false); }
    QByteArray QuickStatus2() const { return quickStatus(true); }

    bool SetOutputVolume1(int percent) {
        if (percent < 0 || percent > 100) return false;
        bool accepted = false;
        runBounded(QStringLiteral("/usr/bin/wpctl"),
                   {QStringLiteral("set-volume"), QStringLiteral("@DEFAULT_AUDIO_SINK@"),
                    QString::number(percent) + QLatin1Char('%')}, &accepted);
        return accepted;
    }

private:
    static QByteArray quickStatus(bool includeNotifications) {
        QString network = QStringLiteral("unavailable");
        const QString networkOutput = runBounded(
            QStringLiteral("/usr/bin/nmcli"),
            {QStringLiteral("-t"), QStringLiteral("-f"), QStringLiteral("TYPE,STATE"), QStringLiteral("device")});
        if (networkOutput.contains(QStringLiteral("wifi:connected"))) network = QStringLiteral("wifi");
        else if (networkOutput.contains(QStringLiteral("ethernet:connected"))) network = QStringLiteral("ethernet");
        else if (!networkOutput.isNull()) network = QStringLiteral("disconnected");

        int volume = -1;
        bool muted = false;
        const QString volumeOutput = runBounded(
            QStringLiteral("/usr/bin/wpctl"),
            {QStringLiteral("get-volume"), QStringLiteral("@DEFAULT_AUDIO_SINK@")});
        const QRegularExpression expression(QStringLiteral(R"(Volume:\s+([0-9]+(?:\.[0-9]+)?))"));
        const auto match = expression.match(volumeOutput);
        if (match.hasMatch()) {
            volume = qBound(0, qRound(match.captured(1).toDouble() * 100.0), 150);
            muted = volumeOutput.contains(QStringLiteral("[MUTED]"));
        }

        QString bluetooth = QStringLiteral("unavailable");
        const QString bluetoothOutput = runBounded(QStringLiteral("/usr/bin/bluetoothctl"), {QStringLiteral("show")});
        if (!bluetoothOutput.isNull()) {
            bluetooth = bluetoothOutput.contains(QStringLiteral("Powered: yes"))
                ? QStringLiteral("on") : QStringLiteral("off");
        }
        QJsonObject result{{QStringLiteral("schema"), includeNotifications ? 2 : 1},
                                         {QStringLiteral("network"), network},
                                         {QStringLiteral("volume_percent"), volume},
                                         {QStringLiteral("muted"), muted},
                                         {QStringLiteral("bluetooth"), bluetooth}};
        if (includeNotifications) {
            bool observed = false;
            const auto modes = runBounded(QStringLiteral("/usr/bin/makoctl"), {QStringLiteral("mode")}, &observed);
            result.insert(QStringLiteral("notifications"), !observed ? QStringLiteral("unavailable")
                : modes.split(QLatin1Char('\n')).contains(QStringLiteral("do-not-disturb"))
                    ? QStringLiteral("quiet") : QStringLiteral("on"));
        }
        return QJsonDocument(result).toJson(QJsonDocument::Compact);
    }

public slots:

    QByteArray ReadClockPreferences1() const {
        const QString path = clockPreferencesPath();
        if (path.isEmpty()) return {};
        const QFileInfo info(path);
        if (!info.exists()) return R"({"time":"24h","date":"weekday"})";
        if (!info.isFile() || info.isSymLink()) return {};
        QFile file(path);
        if (!file.open(QIODevice::ReadOnly)) return {};
        const auto bytes = file.read(129);
        if (bytes.size() > 128) return {};
        const auto value = QJsonDocument::fromJson(bytes).object();
        if (value.size() != 2 || !validClockValues(value.value("time").toString(), value.value("date").toString()))
            return {};
        return QJsonDocument(value).toJson(QJsonDocument::Compact);
    }

    bool SetClockPreferences1(const QString &timeFormat, const QString &dateFormat) {
        const QString path = clockPreferencesPath();
        if (path.isEmpty() || !validClockValues(timeFormat, dateFormat)) return false;
        const QJsonObject prefs{{QStringLiteral("time"), timeFormat}, {QStringLiteral("date"), dateFormat}};
        const auto bytes = QJsonDocument(prefs).toJson(QJsonDocument::Compact);
        QSaveFile file(path);
        if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit()) return false;
        emit ClockPreferencesChanged1();
        return true;
    }

    bool OnboardingRequired1() const {
        if (qEnvironmentVariableIsSet("BLOSSOM_LIVE")) return true;
        const QString stateDirectory = qEnvironmentVariable("STATE_DIRECTORY");
        return stateDirectory.isEmpty() ||
               !QFileInfo::exists(stateDirectory + QStringLiteral("/onboarding-complete"));
    }

    bool CompleteOnboarding1() {
        if (qEnvironmentVariableIsSet("BLOSSOM_LIVE")) return true;
        const QString stateDirectory = qEnvironmentVariable("STATE_DIRECTORY");
        if (stateDirectory.isEmpty()) return false;
        QSaveFile marker(stateDirectory + QStringLiteral("/onboarding-complete"));
        if (!marker.open(QIODevice::WriteOnly | QIODevice::Text)) return false;
        if (marker.write("schema=1\n") != 9) return false;
        return marker.commit();
    }

    // Opens an unprivileged preview only. The root-held installer separately
    // validates the package, binds its transaction and authenticates the user.
    bool OpenDaily1(const QString &action) {
        QStringList command;
        if (action == QStringLiteral("console")) command = {QStringLiteral("/usr/bin/kgx")};
        else if (action == QStringLiteral("files")) command = {QStringLiteral("/usr/bin/nautilus")};
        else if (action == QStringLiteral("settings")) command = {QStringLiteral("/usr/bin/gnome-control-center")};
        else if (action == QStringLiteral("calculator")) command = {QStringLiteral("/usr/bin/gnome-calculator")};
        else if (action == QStringLiteral("browser")) command = {QStringLiteral("/usr/bin/firefox")};
        else {
            QString folder;
            if (action == QStringLiteral("home")) folder = QDir::homePath();
            else if (action == QStringLiteral("workspace")) folder = QDir::homePath() + QStringLiteral("/Workspace");
            else {
                static const QMap<QString, QStandardPaths::StandardLocation> folders{
                    {"downloads",QStandardPaths::DownloadLocation},{"documents",QStandardPaths::DocumentsLocation},
                    {"pictures",QStandardPaths::PicturesLocation},{"music",QStandardPaths::MusicLocation},
                    {"videos",QStandardPaths::MoviesLocation},{"desktop",QStandardPaths::DesktopLocation}};
                if (!folders.contains(action)) return false;
                folder = QStandardPaths::writableLocation(folders[action]);
            }
            // Only user-selected standard folders, no caller paths or shell.
            if (folder.isEmpty() || !QFileInfo(folder).isDir()) return false;
            command = {QStringLiteral("/usr/bin/nautilus"),QStringLiteral("--new-window"),folder};
        }
        if (!QFileInfo(command[0]).isExecutable()) return false;
        QStringList args{"--user","--collect","--quiet","--property=Type=exec","--property=ExitType=cgroup",
            "--property=Slice=app-graphical.slice","--unit=app-blossom-daily@" + QUuid::createUuid().toString(QUuid::WithoutBraces) + ".service","--"};
        args.append(command);
        QProcess job; job.start(QStringLiteral("/usr/bin/systemd-run"),args);
        return job.waitForFinished(4000) && job.exitStatus() == QProcess::NormalExit && job.exitCode() == 0;
    }

    bool ReviewPackageInstall1(const QString &name) {
        static const QRegularExpression safe(QStringLiteral("\\A[a-z0-9][a-z0-9@+_.-]{0,63}\\z"));
        if (!safe.match(name).hasMatch()) { qWarning() << "Package review identifier refused"; return false; }
        return launchPackageReview({name});
    }

    bool ReviewSoftwareRequest1(const QString &query) {
        static const QRegularExpression safe(QStringLiteral("\\A[\\p{L}\\p{N} @+_.?'-]{1,256}\\z"));
        if (query.trimmed().isEmpty() || query.toUtf8().size() > 256 || query.startsWith(QLatin1Char('-')) || !safe.match(query).hasMatch()) return false;
        return launchPackageReview({QStringLiteral("--request"), query});
    }

    bool ReviewRemovalRequest1(const QString &query) {
        static const QRegularExpression safe(QStringLiteral("\\A[\\p{L}\\p{N} @+_.?'-]{1,256}\\z"));
        if (query.trimmed().isEmpty() || query.toUtf8().size() > 256 || query.startsWith(QLatin1Char('-')) || !safe.match(query).hasMatch()) return false;
        return launchPackageReview({QStringLiteral("--remove-request"), query});
    }

    bool Launch1(const QString &action) {
        QStringList command;
        if (action == QStringLiteral("terminal")) command = {QStringLiteral("/usr/bin/foot")};
        else if (action == QStringLiteral("files")) command = {QStringLiteral("/usr/bin/thunar")};
        else if (action == QStringLiteral("browser")) command = {QStringLiteral("/usr/bin/firefox")};
        else if (action == QStringLiteral("editor")) command = {QStringLiteral("/usr/bin/mousepad")};
        else if (action == QStringLiteral("settings")) command = {QStringLiteral("/usr/lib/blossom-os/blossom-settings")};
        else if (action == QStringLiteral("network")) command = {QStringLiteral("/usr/bin/nm-connection-editor")};
        else if (action == QStringLiteral("audio")) command = {QStringLiteral("/usr/bin/pavucontrol")};
        else if (action == QStringLiteral("bluetooth")) command = {QStringLiteral("/usr/bin/blueman-manager")};
        else if (action == QStringLiteral("audio-mute")) command = {QStringLiteral("/usr/bin/wpctl"), QStringLiteral("set-mute"), QStringLiteral("@DEFAULT_AUDIO_SINK@"), QStringLiteral("toggle")};
        else if (action == QStringLiteral("audio-down")) command = {QStringLiteral("/usr/bin/wpctl"), QStringLiteral("set-volume"), QStringLiteral("@DEFAULT_AUDIO_SINK@"), QStringLiteral("5%-")};
        else if (action == QStringLiteral("audio-up")) command = {QStringLiteral("/usr/bin/wpctl"), QStringLiteral("set-volume"), QStringLiteral("@DEFAULT_AUDIO_SINK@"), QStringLiteral("5%+")};
        else if (action == QStringLiteral("notifications")) command = {QStringLiteral("/usr/bin/makoctl"), QStringLiteral("mode"), QStringLiteral("-t"), QStringLiteral("do-not-disturb")};
        else if (action == QStringLiteral("lock")) command = {QStringLiteral("/usr/bin/systemctl"), QStringLiteral("--user"), QStringLiteral("start"), QStringLiteral("blossom-lock.service")};
        else if (action == QStringLiteral("logout")) {
            const auto session = qEnvironmentVariable("XDG_CURRENT_DESKTOP").toLower().split(QLatin1Char(':'));
            if (session.contains(QStringLiteral("labwc")))
                command = {QStringLiteral("/usr/bin/labwc"), QStringLiteral("--exit")};
            else if (session.contains(QStringLiteral("hyprland")))
                command = {QStringLiteral("/usr/bin/hyprctl"), QStringLiteral("dispatch"), QStringLiteral("exit")};
            else return false;
        }
        else if (action == QStringLiteral("installer")) command = {QStringLiteral("/usr/lib/blossom-os/blossom-installer")};
        else if (action == QStringLiteral("restart")) command = {QStringLiteral("/usr/bin/systemctl"), QStringLiteral("reboot")};
        else if (action == QStringLiteral("poweroff")) command = {QStringLiteral("/usr/bin/systemctl"), QStringLiteral("poweroff")};
        else return false;

        const QString targetProgram = command.takeFirst();
        const QFileInfo executable(targetProgram);
        if (!executable.isFile() || !executable.isExecutable()) return false;
        const bool installer = targetProgram == QStringLiteral("/usr/lib/blossom-os/blossom-installer");

        // The D-Bus broker is deliberately sandboxed. Ask the user manager to
        // create a separate transient service so graphical applications do not
        // inherit the broker's home, network, or no-new-privileges restrictions.
        const QString program = QStringLiteral("/usr/bin/systemd-run");
        const QFileInfo runner(program);
        if (!runner.isFile() || !runner.isExecutable()) return false;
        QStringList launchArguments{
            QStringLiteral("--user"), QStringLiteral("--collect"), QStringLiteral("--quiet"),
            QStringLiteral("--property=Type=exec")};
        if (installer) {
            launchArguments << QStringLiteral("--wait")
                            << QStringLiteral("--unit=blossom-installer");
        }
        launchArguments << QStringLiteral("--") << targetProgram;
        launchArguments.append(command);

        if (installer) {
            if (m_installerProcess && m_installerProcess->state() != QProcess::NotRunning)
                return true;
            auto *process = new QProcess(this);
            m_installerProcess = process;
            process->setProgram(program);
            process->setArguments(launchArguments);
            process->setProcessChannelMode(QProcess::MergedChannels);
            process->start();
            if (!process->waitForStarted(2000)) {
                qWarning().noquote() << "Blossom installer failed to start:" << process->errorString();
                m_installerProcess = nullptr;
                process->deleteLater();
                return false;
            }
            if (process->waitForFinished(1500)) {
                qWarning().noquote() << "Blossom installer exited during startup:"
                                     << process->readAll().left(4096);
                m_installerProcess = nullptr;
                process->deleteLater();
                return false;
            }
            connect(process, &QProcess::finished, this, [this, process] {
                if (m_installerProcess == process) m_installerProcess = nullptr;
                process->deleteLater();
            });
            return true;
        }
        QProcess launchJob;
        launchJob.start(program, launchArguments);
        if (!launchJob.waitForFinished(4000)) {
            launchJob.kill();
            launchJob.waitForFinished(500);
            return false;
        }
        return launchJob.exitStatus() == QProcess::NormalExit && launchJob.exitCode() == 0;
    }

signals:
    void ClockPreferencesChanged1();

private:
    bool launchPackageReview(const QStringList &request) {
        const QString path = QStringLiteral("/usr/lib/blossom-os/blossom-app-installer");
        const QFileInfo target(path);
        const uint rootInThisNamespace = QFileInfo(QStringLiteral("/usr")).ownerId();
        if (!target.isFile() || target.isSymLink() || target.ownerId() != rootInThisNamespace || !target.isExecutable() ||
            target.permissions().testFlag(QFileDevice::WriteGroup) || target.permissions().testFlag(QFileDevice::WriteOther)) { qWarning() << "Package review executable failed ownership/mode check" << target.ownerId() << target.permissions(); return false; }
        QProcess job;
        QStringList arguments = {
            QStringLiteral("--user"), QStringLiteral("--collect"), QStringLiteral("--quiet"),
            QStringLiteral("--property=Type=exec"), QStringLiteral("--property=ExitType=cgroup"),
            QStringLiteral("--property=Slice=app-graphical.slice"),
            QStringLiteral("--unit=app-blossom-package-installer@") + QUuid::createUuid().toString(QUuid::WithoutBraces) + QStringLiteral(".service"),
            QStringLiteral("--"), path};
        arguments.append(request);
        job.start(QStringLiteral("/usr/bin/systemd-run"), arguments);
        const bool ok = job.waitForFinished(4000) && job.exitStatus() == QProcess::NormalExit && job.exitCode() == 0;
        if (!ok) qWarning().noquote() << "Package review launch failed:" << job.errorString() << job.readAllStandardError().left(1024);
        return ok;
    }

    static QString clockPreferencesPath() {
        const QString base = qEnvironmentVariable("STATE_DIRECTORY");
        return base.isEmpty() ? QString() : base + QStringLiteral("/clock-preferences.json");
    }

    static bool validClockValues(const QString &time, const QString &date) {
        return (time == QStringLiteral("12h") || time == QStringLiteral("24h")) &&
               (date == QStringLiteral("weekday") || date == QStringLiteral("iso") ||
                date == QStringLiteral("local"));
    }

    QProcess *m_installerProcess = nullptr;

    static QString runBounded(const QString &program, const QStringList &arguments, bool *succeeded = nullptr) {
        QProcess process;
        process.setProgram(program);
        process.setArguments(arguments);
        process.setProcessChannelMode(QProcess::SeparateChannels);
        process.start();
        if (!process.waitForStarted(500) || !process.waitForFinished(1000)) {
            process.kill();
            process.waitForFinished(250);
            return QString();
        }
        const QByteArray output = process.readAllStandardOutput();
        if (process.exitStatus() != QProcess::NormalExit || process.exitCode() != 0 ||
            !process.readAllStandardError().isEmpty() || output.size() > 16 * 1024) return QString();
        if (succeeded) *succeeded = true;
        return QString::fromUtf8(output);
    }
};

int main(int argc, char **argv) {
    QCoreApplication app(argc, argv);
    DesktopLauncher launcher;
    auto bus = QDBusConnection::sessionBus();
    if (!bus.registerService(QStringLiteral("org.blossomos.Desktop1")) ||
        !bus.registerObject(QStringLiteral("/org/blossomos/Desktop1"), &launcher,
                            QDBusConnection::ExportAllSlots | QDBusConnection::ExportAllSignals)) return 1;
    return app.exec();
}

#include "main.moc"
