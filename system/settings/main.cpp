#include "display/report.h"
#include "defaults/applications.h"
#include <QFile>
#include <QProcess>
#include <QTimer>
#include <QGuiApplication>
#include <QLocale>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QStorageInfo>
#include <QSysInfo>
#include <QThread>
#include <QVariantMap>

namespace {
QString readFixedFile(const QString &path, qsizetype maximum) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly)) return {};
    const QByteArray bytes = file.read(maximum + 1);
    if (bytes.size() > maximum) return {};
    return QString::fromUtf8(bytes).trimmed();
}

QString storageSummary(const QStorageInfo &volume) {
    if (!volume.isValid() || !volume.isReady() || volume.bytesTotal() <= 0 ||
        volume.bytesAvailable() < 0) return QStringLiteral("Unavailable");
    const QLocale locale;
    return QStringLiteral("%1 available of %2").arg(
        locale.formattedDataSize(volume.bytesAvailable()), locale.formattedDataSize(volume.bytesTotal()));
}

QString bootSlot() {
    const auto args = readFixedFile(QStringLiteral("/proc/cmdline"), 4096).split(QLatin1Char(' '));
    const bool slotA = args.contains(QStringLiteral("blossom.slot=A"));
    const bool slotB = args.contains(QStringLiteral("blossom.slot=B"));
    if (slotA == slotB) return QStringLiteral("Unspecified by this boot");
    return slotA ? QStringLiteral("A") : QStringLiteral("B");
}
}

class SettingsInfo final : public QObject {
    Q_OBJECT
public:
    using QObject::QObject;
    Q_PROPERTY(QVariantMap displays READ displays NOTIFY displaysChanged)
    QVariantMap displays() const { return m_displays; }
    Q_INVOKABLE void refreshDisplays() {
        if (m_displayProbe) return;
        auto *probe = new QProcess(this);
        m_displayProbe = probe;
        probe->setProgram(QStringLiteral("/usr/bin/wlr-randr"));
        probe->setArguments({QStringLiteral("--json")});
        probe->setStandardErrorFile(QProcess::nullDevice());
        connect(probe, &QProcess::readyReadStandardOutput, this, [this, probe] {
            if (m_displayBytes.size() <= 512 * 1024)
                m_displayBytes += probe->read(512 * 1024 + 1 - m_displayBytes.size());
            if (m_displayBytes.size() > 512 * 1024) probe->kill();
        });
        connect(probe, &QProcess::finished, this, [this, probe](int code, QProcess::ExitStatus exit) {
            if (m_displayBytes.size() <= 512 * 1024)
                m_displayBytes += probe->read(512 * 1024 + 1 - m_displayBytes.size());
            finishDisplayProbe(probe, code == 0 && exit == QProcess::NormalExit ? m_displayBytes : QByteArray{});
        });
        connect(probe, &QProcess::errorOccurred, this, [this, probe](QProcess::ProcessError error) {
            if (error == QProcess::FailedToStart) finishDisplayProbe(probe, {});
        });
        QTimer::singleShot(3000, probe, [probe] { if (probe->state() != QProcess::NotRunning) probe->kill(); });
        probe->start(QIODevice::ReadOnly);
    }

    Q_INVOKABLE QString licenseText(bool font) const {
        return readFixedFile(font ? QStringLiteral("/usr/share/licenses/blossom-shell/IBM-Plex-OFL.txt")
                                  : QStringLiteral("/usr/share/licenses/blossom-shell/Apache-2.0.txt"), 32768);
    }

    Q_INVOKABLE QVariantMap snapshot() const {
        QStorageInfo state;
        for (const auto &mounted : QStorageInfo::mountedVolumes()) {
            if (mounted.rootPath() == QStringLiteral("/state")) {
                state = mounted;
                break;
            }
        }
        constexpr qint64 lowSpaceBytes = 1024LL * 1024 * 1024;
        const bool stateReady = state.isValid() && state.isReady() && state.bytesTotal() > 0 && state.bytesAvailable() >= 0;
        const auto commit = readFixedFile(QStringLiteral("/usr/share/blossom-os/image-source-commit"), 64);
        const int threads = QThread::idealThreadCount();
        return {
            {QStringLiteral("kernel"), QSysInfo::kernelType() + QLatin1Char(' ') + QSysInfo::kernelVersion()},
            {QStringLiteral("architecture"), QSysInfo::currentCpuArchitecture()},
            {QStringLiteral("threads"), threads > 0 ? QString::number(threads) : QStringLiteral("Unavailable")},
            {QStringLiteral("slot"), bootSlot()},
            {QStringLiteral("version"), readFixedFile(QStringLiteral("/usr/share/blossom-os/shell-version"), 40)},
            {QStringLiteral("stateLowSpace"), stateReady && state.bytesAvailable() < lowSpaceBytes},
            {QStringLiteral("image"), commit.isEmpty() ? QStringLiteral("Unavailable") : commit},
            {QStringLiteral("rootStorage"), storageSummary(QStorageInfo::root())},
            {QStringLiteral("stateStorage"), state.isValid()
                ? storageSummary(state) : QStringLiteral("No separate state volume mounted")}
        };
    }
signals:
    void displaysChanged();
private:
    QVariantMap m_displays{{"status",QStringLiteral("loading")}};
    QProcess *m_displayProbe = nullptr;
    QByteArray m_displayBytes;

    void finishDisplayProbe(QProcess *probe, const QByteArray &output) {
        if (probe != m_displayProbe) return;
        const auto result = displayReport(output);
        m_displayProbe = nullptr;
        m_displayBytes.clear();
        probe->deleteLater();
        if (m_displays == result) return;
        m_displays = result;
        emit displaysChanged();
    }
};

int main(int argc, char *argv[]) {
    QGuiApplication app(argc, argv);
    app.setDesktopFileName(QStringLiteral("org.blossomos.Settings"));
    app.setApplicationDisplayName(QStringLiteral("Settings"));
    SettingsInfo info;
    DefaultApplications defaults;
    QQmlApplicationEngine engine;
    engine.rootContext()->setContextProperty(QStringLiteral("settingsInfo"), &info);
    engine.rootContext()->setContextProperty(QStringLiteral("defaultApplications"), &defaults);
    engine.load(QUrl(QStringLiteral("file:///usr/share/blossom-os/shell/Settings.qml")));
    return engine.rootObjects().isEmpty() ? 1 : app.exec();
}

#include "main.moc"
