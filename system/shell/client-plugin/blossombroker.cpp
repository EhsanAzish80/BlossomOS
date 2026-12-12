#include "blossombroker.h"

#include <QDBusError>
#include <QDBusInterface>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDateTime>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QStringList>
#include <QRegularExpression>
#include <QSet>
#include <utility>

#include <chrono>

namespace {
constexpr auto BusName = "org.blossomos.Shell1";
constexpr auto ObjectPath = "/org/blossomos/Shell1";
constexpr auto Interface = "org.blossomos.Shell1";
constexpr quint16 ProtocolVersion = 1;
constexpr qsizetype MaxReplyBytes = 32 * 1024;
constexpr qsizetype MaxAgentPromptBytes = 4 * 1024;
constexpr quint16 ActivityLimit = 64;
constexpr qulonglong MaxApprovalDelayMs = 60 * 1000;
constexpr qulonglong MaxBatteryLifetimeMs = 5 * 1000;
constexpr qulonglong MaxNetworkLifetimeMs = 5 * 1000;
constexpr qsizetype MaxFailureReasonCharacters = 240;
constexpr qsizetype MaxCommandRows = 12;

bool safeDisplayText(const QString &text, qsizetype limit) {
    if (text.size() > limit) return false;
    for (const auto character : text) {
        if (!character.isPrint() && character != QLatin1Char('\n')) return false;
    }
    return true;
}

bool safeWorkspaceText(const QString &content) {
    if (content.toUtf8().size() > 8 * 1024) return false;
    for (const auto code : content.toUcs4()) {
        if ((QChar::category(code) == QChar::Other_Control && code != '\n' && code != '\t') ||
            code == 0x00ad || code == 0x061c || (code >= 0x200b && code <= 0x200f) ||
            (code >= 0x2028 && code <= 0x202e) || (code >= 0x2060 && code <= 0x206f) ||
            code == 0xfeff || (code >= 0xe0000 && code <= 0xe007f)) return false;
    }
    return true;
}

bool validRowId(const QString &id) {
    if (id.size() != 32) return false;
    for (const auto character : id) {
        if (!(character >= QLatin1Char('0') && character <= QLatin1Char('9')) && !(character >= QLatin1Char('a') && character <= QLatin1Char('f')))
            return false;
    }
    return true;
}

QDBusInterface fixedInterface() {
    return QDBusInterface(QString::fromLatin1(BusName), QString::fromLatin1(ObjectPath),
                          QString::fromLatin1(Interface), QDBusConnection::sessionBus());
}

QDBusInterface desktopInterface() {
    return QDBusInterface(QStringLiteral("org.blossomos.Desktop1"),
                          QStringLiteral("/org/blossomos/Desktop1"),
                          QStringLiteral("org.blossomos.Desktop1"),
                          QDBusConnection::sessionBus());
}

QJsonObject boundedObject(const QByteArray &bytes, bool *ok) {
    *ok = false;
    if (bytes.size() > MaxReplyBytes) {
        return {};
    }
    QJsonParseError error;
    const auto document = QJsonDocument::fromJson(bytes, &error);
    if (error.error != QJsonParseError::NoError || !document.isObject()) {
        return {};
    }
    *ok = true;
    return document.object();
}

QString boundedFailureReason(const QString &reason) {
    QString result;
    result.reserve(qMin(reason.size(), MaxFailureReasonCharacters));
    for (const auto character : reason.left(MaxFailureReasonCharacters)) {
        if (character.isPrint() || character == QLatin1Char(' ')) {
            result.append(character);
        } else {
            result.append(QChar::Space);
        }
    }
    return result.simplified();
}

QString decisionFailureReason(const QDBusError &error) {
    if (error.type() == QDBusError::AccessDenied) {
        return QStringLiteral("The approval was rejected or expired.");
    }
    const QString detail = boundedFailureReason(error.message());
    return detail.isEmpty() ? QStringLiteral("The approval service became unavailable.") : detail;
}
} // namespace

BlossomBroker::BlossomBroker(QObject *parent) : QObject(parent) {
    m_serviceWatcher.setConnection(QDBusConnection::sessionBus());
    m_serviceWatcher.setWatchMode(QDBusServiceWatcher::WatchForUnregistration);
    m_serviceWatcher.addWatchedService(QString::fromLatin1(BusName));
    connect(&m_serviceWatcher, &QDBusServiceWatcher::serviceUnregistered,
            this, [this](const QString &) {
                ++m_serviceGeneration;
                applicationServiceLost();
                ++m_commandGeneration;
                m_commandRows.clear();
                emit commandRowsChanged();
                setCommandState(QStringLiteral("error"), QStringLiteral("The Blossom service became unavailable."));
                failClosed();
            });
    m_applicationTimer.setSingleShot(true);
    connect(&m_applicationTimer, &QTimer::timeout, this, &BlossomBroker::fetchApplications);
    m_expiryTimer.setSingleShot(true);
    connect(&m_expiryTimer, &QTimer::timeout, this, &BlossomBroker::cancelPending);
    m_batteryExpiryTimer.setSingleShot(true);
    connect(&m_batteryExpiryTimer, &QTimer::timeout, this, &BlossomBroker::refreshBattery);
    m_networkExpiryTimer.setSingleShot(true);
    connect(&m_networkExpiryTimer, &QTimer::timeout, this, &BlossomBroker::refreshNetwork);
    m_quickStatusTimer.setInterval(5000);
    connect(&m_quickStatusTimer, &QTimer::timeout, this, &BlossomBroker::refreshQuickStatus);
    m_quickStatusTimer.start();
    QDBusConnection::sessionBus().connect(QStringLiteral("org.blossomos.Desktop1"),
        QStringLiteral("/org/blossomos/Desktop1"), QStringLiteral("org.blossomos.Desktop1"),
        QStringLiteral("ClockPreferencesChanged1"), this, SLOT(refreshClockPreferences()));
    refreshClockPreferences();
    refreshOnboarding();
}

QString BlossomBroker::state() const { return m_state; }
QVariantMap BlossomBroker::preview() const { return m_preview; }
QVariantList BlossomBroker::activity() const { return m_activity; }
QVariantMap BlossomBroker::battery() const { return m_battery; }
QVariantMap BlossomBroker::network() const { return m_network; }
QVariantMap BlossomBroker::quickStatus() const { return m_quickStatus; }
bool BlossomBroker::liveEnvironment() const {
    return qEnvironmentVariableIsSet("BLOSSOM_LIVE");
}
QString BlossomBroker::desktopMessage() const { return m_desktopMessage; }
QString BlossomBroker::failureReason() const { return m_failureReason; }
bool BlossomBroker::onboardingRequired() const { return m_onboardingRequired; }
QVariantList BlossomBroker::commandRows() const { return m_commandRows; }
QString BlossomBroker::commandState() const { return m_commandState; }
QString BlossomBroker::commandMessage() const { return m_commandMessage; }


namespace {
constexpr qsizetype CatalogueReplyLimit = 512 * 1024;
constexpr qsizetype CatalogueRowLimit = 512;

bool decodeApplications(const QByteArray &bytes, const QString &known, QString &generation,
                        QVariantList &rows, bool &unchanged) {
    if (bytes.size() > CatalogueReplyLimit) return false;
    const auto object = QJsonDocument::fromJson(bytes).object();
    generation = object.value(QStringLiteral("generation")).toString();
    bool validGeneration = false;
    const auto number = generation.toULongLong(&validGeneration);
    const auto same = object.value(QStringLiteral("unchanged"));
    const auto items = object.value(QStringLiteral("rows"));
    if (object.size() != 3 || !validGeneration || number == 0 ||
        QString::number(number) != generation || !same.isBool() || !items.isArray()) return false;
    unchanged = same.toBool();
    if (unchanged) return generation == known && items.toArray().isEmpty();
    const auto array = items.toArray();
    if (array.size() > CatalogueRowLimit) return false;
    static const QRegularExpression iconName(QStringLiteral("\\A[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\\z"));
    QSet<QString> ids;
    for (const auto value : array) {
        const auto row = value.toObject();
        const auto id = row.value(QStringLiteral("id")).toString();
        const auto name = row.value(QStringLiteral("name")).toString();
        const auto origin = row.value(QStringLiteral("origin")).toString();
        const auto icon = row.value(QStringLiteral("icon"));
        if (row.size() != 4 || !validRowId(id) || ids.contains(id) || name.isEmpty() ||
            name.toUtf8().size() > 255 || !icon.isString() ||
            !(origin == QStringLiteral("system") || origin == QStringLiteral("user_installed")) ||
            !(icon.toString().isEmpty() || iconName.match(icon.toString()).hasMatch())) return false;
        auto scalars = name.toStdU32String();
        for (auto &scalar : scalars) {
            if (!QChar::isPrint(scalar)) scalar = QChar::ReplacementCharacter;
        }
        auto displayed = row.toVariantMap();
        displayed.insert(QStringLiteral("name"), QString::fromStdU32String(scalars));
        ids.insert(id);
        rows.append(displayed);
    }
    return true;
}
} // namespace

void BlossomBroker::setApplicationStatus(const QString &state, const QString &message) {
    if (m_applicationState == state && m_applicationMessage == message) return;
    m_applicationState = state;
    m_applicationMessage = message;
    emit applicationStatusChanged();
}

void BlossomBroker::invalidateApplicationRows() {
    m_catalogueGeneration.clear();
    if (!m_applicationRows.isEmpty()) {
        m_applicationRows.clear();
        emit applicationRowsChanged();
    }
}

void BlossomBroker::closeApplications() {
    m_applicationsOpen = false;
    ++m_applicationRevision;
    m_applicationTimer.stop();
    m_applicationQuery.clear();
    m_queuedApplication.clear();
    m_applicationLaunchNotice.clear();
    invalidateApplicationRows();
    setApplicationStatus(QStringLiteral("closed"));
}

void BlossomBroker::applicationServiceLost() {
    if (!m_applicationsOpen) return;
    ++m_applicationRevision;
    m_queuedApplication.clear();
    m_applicationLaunchNotice.clear();
    invalidateApplicationRows();
    setApplicationStatus(QStringLiteral("error"), QStringLiteral("Applications are unavailable. Reconnecting…"));
    m_applicationTimer.start(2000);
}

void BlossomBroker::searchApplications(const QString &query) {
    const bool opening = !m_applicationsOpen;
    if (!opening && query == m_applicationQuery) return;
    ++m_applicationRevision;
    m_applicationsOpen = true;
    m_applicationQuery = query;
    m_queuedApplication.clear();
    m_applicationLaunchNotice.clear();
    m_applicationTimer.stop();
    invalidateApplicationRows();
    if (query.toUtf8().size() > MaxAgentPromptBytes || query.contains(QChar::Null)) {
        setApplicationStatus(QStringLiteral("invalid"), QStringLiteral("Shorten the search to 4096 bytes."));
        return;
    }
    setApplicationStatus(QStringLiteral("loading"));
    m_applicationTimer.start(opening ? 0 : 140);
}

void BlossomBroker::finishApplicationCall(quint64 revision) {
    m_applicationCallPending = false;
    if (!m_applicationsOpen || m_applicationState == QStringLiteral("invalid")) return;
    if (revision != m_applicationRevision) {
        m_applicationTimer.start(0);
    } else if (!m_queuedApplication.isEmpty()) {
        const QString selected = std::exchange(m_queuedApplication, {});
        activateApplication(selected);
    } else {
        m_applicationTimer.start(2000);
    }
}

void BlossomBroker::fetchApplications() {
    if (!m_applicationsOpen || m_applicationCallPending || m_applicationState == QStringLiteral("invalid")) return;
    const auto revision = m_applicationRevision;
    const auto known = m_catalogueGeneration;
    const QJsonObject request{{QStringLiteral("version"), ProtocolVersion},
                              {QStringLiteral("query"), m_applicationQuery},
                              {QStringLiteral("known_generation"), known}};
    m_applicationCallPending = true;
    auto *watcher = new QDBusPendingCallWatcher(fixedInterface().asyncCall(
        QStringLiteral("QueryApplications1"), QJsonDocument(request).toJson(QJsonDocument::Compact)), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, revision, known] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (revision == m_applicationRevision && m_applicationsOpen) {
            QString generation;
            QVariantList rows;
            bool unchanged = false;
            if (reply.isError() || !decodeApplications(reply.value(), known, generation, rows, unchanged)) {
                m_queuedApplication.clear();
                invalidateApplicationRows();
                setApplicationStatus(QStringLiteral("error"), QStringLiteral("Could not read installed applications. Retrying…"));
            } else {
                m_catalogueGeneration = generation;
                if (!unchanged) {
                    m_applicationRows = rows;
                    emit applicationRowsChanged();
                }
                if (m_queuedApplication.isEmpty())
                    setApplicationStatus(QStringLiteral("ready"), m_applicationLaunchNotice);
            }
        }
        finishApplicationCall(revision);
    });
}

void BlossomBroker::activateApplication(const QString &rowId) {
    if (!m_applicationsOpen || !validRowId(rowId) ||
        !(m_applicationState == QStringLiteral("ready") || m_applicationState == QStringLiteral("opening"))) return;
    bool listed = false;
    for (const auto &item : std::as_const(m_applicationRows)) {
        if (item.toMap().value(QStringLiteral("id")).toString() == rowId) {
            listed = true;
            break;
        }
    }
    if (!listed) {
        m_applicationLaunchNotice = QStringLiteral("Applications changed. Choose an app again.");
        setApplicationStatus(QStringLiteral("ready"), m_applicationLaunchNotice);
        m_applicationTimer.start(2000);
        return;
    }
    if (m_applicationCallPending) {
        if (m_applicationState == QStringLiteral("opening")) return;
        m_queuedApplication = rowId;
        setApplicationStatus(QStringLiteral("opening"));
        return;
    }
    m_applicationTimer.stop();
    setApplicationStatus(QStringLiteral("opening"));
    m_applicationCallPending = true;
    const auto revision = m_applicationRevision;
    const QJsonObject request{{QStringLiteral("version"), ProtocolVersion},
                              {QStringLiteral("row_id"), rowId}};
    auto *watcher = new QDBusPendingCallWatcher(fixedInterface().asyncCall(
        QStringLiteral("ActivateApplication1"), QJsonDocument(request).toJson(QJsonDocument::Compact)), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, revision] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (revision == m_applicationRevision && m_applicationsOpen) {
            bool ok = false;
            if (!reply.isError()) {
                const auto result = boundedObject(reply.value(), &ok);
                ok = ok && result.size() == 1 && result.value(QStringLiteral("status")).toString() == QStringLiteral("launched");
            }
            if (ok) {
                closeApplications();
                emit applicationLaunched();
            } else {
                invalidateApplicationRows();
                m_applicationLaunchNotice = QStringLiteral("Could not open that app. Choose it again after the list refreshes.");
                setApplicationStatus(QStringLiteral("error"), m_applicationLaunchNotice);
            }
        }
        finishApplicationCall(revision);
    });
}

void BlossomBroker::setCommandState(const QString &state, const QString &message) {
    if (m_commandState != state) {
        m_commandState = state;
        emit commandStateChanged();
    }
    if (m_commandMessage != message) {
        m_commandMessage = message;
        emit commandMessageChanged();
    }
}

void BlossomBroker::queryCommandBar(const QString &query) {
    const QByteArray queryBytes = query.toUtf8();
    const quint64 commandGeneration = ++m_commandGeneration;
    if (queryBytes.isEmpty()) {
        if (!m_commandRows.isEmpty()) {
            m_commandRows.clear();
            emit commandRowsChanged();
        }
        setCommandState(QStringLiteral("idle"));
        return;
    }
    if (queryBytes.size() > MaxAgentPromptBytes || query.contains(QChar::Null)) {
        setCommandState(QStringLiteral("error"), QStringLiteral("That request is too long."));
        return;
    }
    const QJsonObject request{{QStringLiteral("version"), ProtocolVersion},
                              {QStringLiteral("query"), query}};
    if (!m_commandRows.isEmpty()) {
        m_commandRows.clear();
        emit commandRowsChanged();
    }
    const auto call = fixedInterface().asyncCall(QStringLiteral("QueryCommandBar1"),
        QJsonDocument(request).toJson(QJsonDocument::Compact));
    setCommandState(QStringLiteral("querying"));
    watchCommandRows(call, commandGeneration);
}

void BlossomBroker::queryCommandSuggestions() {
    const quint64 commandGeneration = ++m_commandGeneration;
    if (!m_commandRows.isEmpty()) {
        m_commandRows.clear();
        emit commandRowsChanged();
    }
    const auto call = fixedInterface().asyncCall(QStringLiteral("QueryCommandSuggestions1"),
        QVariant::fromValue(ProtocolVersion));
    setCommandState(QStringLiteral("querying"));
    watchCommandRows(call, commandGeneration);
}

void BlossomBroker::watchCommandRows(
    const QDBusPendingCall &call,
    quint64 commandGeneration
) {
    auto *watcher = new QDBusPendingCallWatcher(call, this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this,
            [this, watcher, commandGeneration] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (commandGeneration != m_commandGeneration) return;
        if (reply.isError() || reply.value().size() > MaxReplyBytes) {
            setCommandState(QStringLiteral("error"), QStringLiteral("Blossom could not search right now."));
            return;
        }
        QJsonParseError error;
        const auto document = QJsonDocument::fromJson(reply.value(), &error);
        if (error.error != QJsonParseError::NoError || !document.isArray() ||
            document.array().size() > MaxCommandRows) {
            setCommandState(QStringLiteral("error"), QStringLiteral("Blossom returned an invalid result."));
            return;
        }
        QVariantList rows;
        const QStringList kinds{QStringLiteral("application"), QStringLiteral("workspace_file"),
            QStringLiteral("workspace_create"), QStringLiteral("ask_blossom"),
            QStringLiteral("invalid_create"), QStringLiteral("unsupported")};
        for (const auto value : document.array()) {
            if (!value.isObject()) { rows.clear(); break; }
            const auto row = value.toObject();
            const QString id = row.value(QStringLiteral("id")).toString();
            const QString kind = row.value(QStringLiteral("kind")).toString();
            const QString title = row.value(QStringLiteral("title")).toString();
            const QString detail = row.value(QStringLiteral("detail")).toString();
            const auto badges = row.value(QStringLiteral("badges")).toArray();
            bool validBadges = badges.size() <= 3;
            const QStringList tones{QStringLiteral("local"), QStringLiteral("approval"),
                QStringLiteral("model"), QStringLiteral("neutral")};
            for (const auto badgeValue : badges) {
                if (!badgeValue.isObject()) { validBadges = false; break; }
                const auto badge = badgeValue.toObject();
                if (badge.size() != 2 || !safeDisplayText(badge.value(QStringLiteral("text")).toString(), 128) ||
                    !tones.contains(badge.value(QStringLiteral("tone")).toString())) {
                    validBadges = false; break;
                }
            }
            if (row.size() != 5 || !validRowId(id) || !kinds.contains(kind) || !validBadges ||
                !safeDisplayText(title, 512) || !safeDisplayText(detail, 4096)) {
                rows.clear(); break;
            }
            rows.append(row.toVariantMap());
        }
        if (rows.size() != document.array().size()) {
            setCommandState(QStringLiteral("error"), QStringLiteral("Blossom returned an invalid result."));
            return;
        }
        m_commandRows = rows;
        emit commandRowsChanged();
        setCommandState(QStringLiteral("ready"));
    });
}

void BlossomBroker::activateCommandRow(const QString &rowId) {
    if (!validRowId(rowId) || m_commandState != QStringLiteral("ready")) return;
    QVariantMap selected;
    for (const auto &value : std::as_const(m_commandRows)) {
        const auto row = value.toMap();
        if (row.value(QStringLiteral("id")).toString() == rowId) {
            selected = row;
            break;
        }
    }
    if (selected.isEmpty()) return;
    const bool previewFile = selected.value(QStringLiteral("kind")).toString() == QStringLiteral("workspace_file");
    const QString expectedName = selected.value(QStringLiteral("title")).toString();
    const QJsonObject request{{QStringLiteral("version"), ProtocolVersion},
                              {QStringLiteral("row_id"), rowId}};
    const quint64 commandGeneration = ++m_commandGeneration;
    auto *watcher = new QDBusPendingCallWatcher(
        fixedInterface().asyncCall(QStringLiteral("ActivateCommandRow1"),
            QJsonDocument(request).toJson(QJsonDocument::Compact)), this);
    setCommandState(QStringLiteral("activating"));
    connect(watcher, &QDBusPendingCallWatcher::finished, this,
            [this, watcher, commandGeneration, previewFile, expectedName] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (commandGeneration != m_commandGeneration) return;
        if (reply.isError()) {
            setCommandState(QStringLiteral("error"), previewFile
                ? QStringLiteral("This file changed or cannot be previewed. Search for it again.")
                : QStringLiteral("That result expired or could not be opened."));
            return;
        }
        bool parsed = false;
        const auto object = boundedObject(reply.value(), &parsed);
        if (previewFile) {
            const auto content = object.value(QStringLiteral("content"));
            if (!parsed || object.size() != 3 ||
                object.value(QStringLiteral("status")) != QStringLiteral("workspace_text") ||
                object.value(QStringLiteral("name")) != expectedName ||
                !content.isString() || !safeWorkspaceText(content.toString())) {
                setCommandState(QStringLiteral("error"), QStringLiteral("This file cannot be previewed."));
                return;
            }
            setCommandState(QStringLiteral("completed"));
            emit workspaceTextReady(expectedName, content.toString());
            return;
        }
        if (parsed && object.size() == 1 && object.value(QStringLiteral("status")) == QStringLiteral("launched")) {
            setCommandState(QStringLiteral("completed"), QStringLiteral("Opened."));
            return;
        }
        handleOutcome(reply.value());
        if (m_state == QStringLiteral("unsupported")) {
            setCommandState(QStringLiteral("result"),
                QStringLiteral("Blossom can't do this yet. Today it can create one file in your workspace."));
        } else if (m_state == QStringLiteral("model_failed")) {
            setCommandState(QStringLiteral("result"),
                QStringLiteral("Blossom couldn't work out that request. Nothing was done."));
        } else {
            setCommandState(QStringLiteral("completed"));
        }
    });
}

void BlossomBroker::openTerminal() {
    launchDesktop(QStringLiteral("terminal"));
}

void BlossomBroker::openInstaller() {
    if (!liveEnvironment()) {
        return;
    }
    launchDesktop(QStringLiteral("installer"));
}

void BlossomBroker::openFiles() {
    launchDesktop(QStringLiteral("files"));
}

void BlossomBroker::openBrowser() {
    launchDesktop(QStringLiteral("browser"));
}

void BlossomBroker::openEditor() {
    launchDesktop(QStringLiteral("editor"));
}

void BlossomBroker::openSettings() {
    launchDesktop(QStringLiteral("settings"));
}

void BlossomBroker::openNetworkSettings() {
    launchDesktop(QStringLiteral("network"));
}

void BlossomBroker::openAudioSettings() {
    launchDesktop(QStringLiteral("audio"));
}

void BlossomBroker::openBluetoothSettings() {
    launchDesktop(QStringLiteral("bluetooth"));
}

void BlossomBroker::toggleAudioMute() {
    launchDesktop(QStringLiteral("audio-mute"));
}

void BlossomBroker::lowerVolume() {
    launchDesktop(QStringLiteral("audio-down"));
}

void BlossomBroker::setOutputVolume(int percent) {
    if (percent < 0 || percent > 100) return;
    auto *watcher = new QDBusPendingCallWatcher(
        desktopInterface().asyncCall(QStringLiteral("SetOutputVolume1"), percent), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher] {
        const QDBusPendingReply<bool> reply = *watcher;
        watcher->deleteLater();
        if (reply.isError() || !reply.value()) {
            m_desktopMessage = QStringLiteral("Could not change the output volume.");
            emit desktopMessageChanged();
        }
        refreshQuickStatus();
    });
}

void BlossomBroker::raiseVolume() {
    launchDesktop(QStringLiteral("audio-up"));
}

void BlossomBroker::toggleDoNotDisturb() {
    launchDesktop(QStringLiteral("notifications"));
}

void BlossomBroker::lockScreen() {
    launchDesktop(QStringLiteral("lock"));
}

void BlossomBroker::logOut() {
    launchDesktop(QStringLiteral("logout"));
}

void BlossomBroker::restartSystem() {
    launchDesktop(QStringLiteral("restart"));
}

void BlossomBroker::powerOff() {
    launchDesktop(QStringLiteral("poweroff"));
}

namespace {
bool validClockPreference(const QString &time, const QString &date) {
    return (time == QStringLiteral("12h") || time == QStringLiteral("24h")) &&
           (date == QStringLiteral("weekday") || date == QStringLiteral("iso") || date == QStringLiteral("local"));
}
}

void BlossomBroker::refreshClockPreferences() {
    if (m_clockWritePending) return;
    const auto revision = ++m_clockRevision;
    auto *watcher = new QDBusPendingCallWatcher(desktopInterface().asyncCall(
        QStringLiteral("ReadClockPreferences1")), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, revision, watcher] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (revision != m_clockRevision) return;
        const auto value = !reply.isError() && reply.value().size() <= 128
            ? QJsonDocument::fromJson(reply.value()).object() : QJsonObject{};
        const bool valid = value.size() == 2 && validClockPreference(
            value.value("time").toString(), value.value("date").toString());
        if (valid && value.toVariantMap() != m_clockPreferences) {
            m_clockPreferences = value.toVariantMap();
            emit clockPreferencesChanged();
        }
        if (!valid && !m_clockWritePending) {
            m_clockStatus = QStringLiteral("Could not read clock preferences.");
            emit clockStatusChanged();
        }
    });
}

void BlossomBroker::setClockPreferences(const QString &timeFormat, const QString &dateFormat) {
    if (!validClockPreference(timeFormat, dateFormat)) return;
    const QVariantMap requested{{QStringLiteral("time"), timeFormat}, {QStringLiteral("date"), dateFormat}};
    if (m_clockPreferences == requested) return;
    ++m_clockRevision;
    m_clockPreferences = requested;
    emit clockPreferencesChanged();
    if (!m_clockWritePending) writeClockPreferences();
}

void BlossomBroker::writeClockPreferences() {
    const auto requested = m_clockPreferences;
    m_clockWritePending = true;
    m_clockStatus = QStringLiteral("Saving…");
    emit clockStatusChanged();
    auto *watcher = new QDBusPendingCallWatcher(desktopInterface().asyncCall(
        QStringLiteral("SetClockPreferences1"), requested.value("time").toString(),
        requested.value("date").toString()), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, requested, watcher] {
        const QDBusPendingReply<bool> reply = *watcher;
        watcher->deleteLater();
        if (m_clockPreferences != requested) {
            // A later edit already includes the user's latest choice in both fields.
            writeClockPreferences();
            return;
        }
        m_clockWritePending = false;
        m_clockStatus = reply.isError() || !reply.value() ? QStringLiteral("Could not save clock preferences.")
                                                          : QStringLiteral("Clock preferences saved.");
        emit clockStatusChanged();
        refreshClockPreferences();
    });
}

void BlossomBroker::refreshQuickStatus() {
    const quint64 generation = ++m_quickStatusGeneration;
    auto *watcher = new QDBusPendingCallWatcher(
        desktopInterface().asyncCall(QStringLiteral("QuickStatus2")), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, generation] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (generation != m_quickStatusGeneration) return;
        if (reply.isError() || reply.value().size() > 16 * 1024) {
            clearQuickStatus();
            return;
        }
        bool parsed = false;
        const auto object = boundedObject(reply.value(), &parsed);
        const QString network = object.value(QStringLiteral("network")).toString();
        const QString bluetooth = object.value(QStringLiteral("bluetooth")).toString();
        const int volume = object.value(QStringLiteral("volume_percent")).toInt(-1);
        const QString notifications = object.value(QStringLiteral("notifications")).toString();
        if (!parsed || object.size() != 6 || object.value(QStringLiteral("schema")).toInt() != 2 ||
            !QStringList{QStringLiteral("on"), QStringLiteral("quiet"), QStringLiteral("unavailable")}.contains(notifications) ||
            !QStringList{QStringLiteral("wifi"), QStringLiteral("ethernet"), QStringLiteral("disconnected"), QStringLiteral("unavailable")}.contains(network) ||
            !QStringList{QStringLiteral("on"), QStringLiteral("off"), QStringLiteral("unavailable")}.contains(bluetooth) ||
            !object.value(QStringLiteral("muted")).isBool() || volume < -1 || volume > 150) {
            clearQuickStatus();
            return;
        }
        m_quickStatus = object.toVariantMap();
        emit quickStatusChanged();
    });
}

void BlossomBroker::launchDesktop(const QString &action) {
    m_desktopMessage = action == QStringLiteral("installer")
        ? QStringLiteral("Opening the Blossom OS installer…")
        : QStringLiteral("Opening %1…").arg(action);
    emit desktopMessageChanged();
    auto *watcher = new QDBusPendingCallWatcher(
        desktopInterface().asyncCall(QStringLiteral("Launch1"), action), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, action] {
        const QDBusPendingReply<bool> reply = *watcher;
        watcher->deleteLater();
        m_desktopMessage = reply.isError() || !reply.value()
            ? QStringLiteral("Could not open %1. Try again or open Terminal for recovery.").arg(action)
            : QStringLiteral("Opened %1.").arg(action);
        emit desktopMessageChanged();
        if (action.startsWith(QStringLiteral("audio")) || action == QStringLiteral("bluetooth") ||
            action == QStringLiteral("network") || action == QStringLiteral("notifications")) refreshQuickStatus();
    });
}

void BlossomBroker::refreshOnboarding() {
    auto *watcher = new QDBusPendingCallWatcher(
        desktopInterface().asyncCall(QStringLiteral("OnboardingRequired1")), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher] {
        const QDBusPendingReply<bool> reply = *watcher;
        watcher->deleteLater();
        const bool required = reply.isError() ? true : reply.value();
        if (required != m_onboardingRequired) {
            m_onboardingRequired = required;
            emit onboardingRequiredChanged();
        }
    });
}

void BlossomBroker::dismissOnboarding() {
    auto *watcher = new QDBusPendingCallWatcher(
        desktopInterface().asyncCall(QStringLiteral("CompleteOnboarding1")), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher] {
        const QDBusPendingReply<bool> reply = *watcher;
        watcher->deleteLater();
        if (!reply.isError() && reply.value() && m_onboardingRequired) {
            m_onboardingRequired = false;
            emit onboardingRequiredChanged();
        }
    });
}

void BlossomBroker::requestSystemUname() {
    if (m_state == QStringLiteral("requesting") || m_state == QStringLiteral("waiting") ||
        m_state == QStringLiteral("submitting") || m_state == QStringLiteral("cancelling")) {
        return;
    }
    const quint64 generation = m_serviceGeneration;
    auto interface = fixedInterface();
    auto *watcher = new QDBusPendingCallWatcher(
        interface.asyncCall(QStringLiteral("StartSystemUname1"), QVariant::fromValue(ProtocolVersion)), this);
    setState(QStringLiteral("requesting"));
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, generation] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (generation != m_serviceGeneration) {
            failClosed();
            return;
        }
        if (reply.isError()) {
            failClosed();
            return;
        }
        handleOutcome(reply.value());
    });
}

void BlossomBroker::clearChat() {
    ++m_chatEpoch;
    if (!m_installPackage.isEmpty() || !m_installQuery.isEmpty()) { m_installPackage.clear(); m_installQuery.clear(); m_removeRequest = false; emit installPackageChanged(); }
    m_chatHistory = {};
    if (!m_chatReply.isEmpty()) { m_chatReplyVerified = false; m_chatReply.clear(); emit chatReplyChanged(); }
}

void BlossomBroker::askBlossom(const QString &prompt) {
    if (m_state == QStringLiteral("requesting") || m_state == QStringLiteral("waiting") ||
        m_state == QStringLiteral("submitting") || m_state == QStringLiteral("cancelling")) return;
    if (prompt.toUtf8().isEmpty() || prompt.toUtf8().size() > MaxAgentPromptBytes || prompt.contains(QChar::Null)) {
        failClosed(QStringLiteral("Enter a request of at most 4096 UTF-8 bytes.")); return;
    }
    const quint64 generation = m_serviceGeneration;
    const quint64 epoch = m_chatEpoch;
    const QJsonObject request{{QStringLiteral("version"), ProtocolVersion},
        {QStringLiteral("prompt"), prompt}, {QStringLiteral("history"), m_chatHistory}};
    const QByteArray bytes = QJsonDocument(request).toJson(QJsonDocument::Compact);
    if (bytes.size() > 32768) { clearChat(); failClosed(QStringLiteral("Chat context is full. Please send your question again.")); return; }
    m_installPackage.clear(); m_installQuery.clear(); m_removeRequest = false; emit installPackageChanged();
    m_chatReplyVerified = false; m_chatReply.clear(); emit chatReplyChanged();
    clearFailureReason();
    auto interface = fixedInterface();
    interface.setTimeout(185000);
    auto *watcher = new QDBusPendingCallWatcher(interface.asyncCall(QStringLiteral("AskBlossom1"), bytes), this);
    setState(QStringLiteral("requesting"));
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, generation, epoch, prompt] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (generation != m_serviceGeneration) { failClosed(); return; }
        if (reply.isError()) {
            failClosed(reply.error().type() == QDBusError::InvalidArgs
                ? QStringLiteral("Describe an app or use a supported file request. Commands, paths and options are not accepted. Nothing was changed.")
                : QStringLiteral("Blossom is unavailable. Nothing was changed.")); return;
        }
        QJsonParseError error;
        const QJsonDocument doc = QJsonDocument::fromJson(reply.value(), &error);
        if (reply.value().size() > 32768 || error.error != QJsonParseError::NoError || !doc.isObject()) { failClosed(); return; }
        const QJsonObject result = doc.object();
        const QString status = result.value(QStringLiteral("status")).toString();
        if (status == QStringLiteral("install_unavailable") && result.size() == 1) { failClosed(QStringLiteral("The reviewed package installer is unavailable. Nothing was installed.")); return; }
        if (status == QStringLiteral("install_search") || status == QStringLiteral("remove_search")) {
            if (epoch != m_chatEpoch) { setState(QStringLiteral("idle")); return; }
            const QString query = result.value(QStringLiteral("query")).toString();
            static const QRegularExpression safeQuery(QStringLiteral("\\A[\\p{L}\\p{N} @+_.?'-]{1,256}\\z"));
            if (result.size() != 2 || query.toUtf8().size() > 256 || query.startsWith(QLatin1Char('-')) || !safeQuery.match(query).hasMatch()) { failClosed(); return; }
            clearChat(); m_removeRequest = status == QStringLiteral("remove_search"); m_installQuery = query; emit installPackageChanged();
            setState(QStringLiteral("install_review")); return;
        }
        if (status == QStringLiteral("install_review")) {
            if (epoch != m_chatEpoch) { setState(QStringLiteral("idle")); return; }
            static const QRegularExpression safe(QStringLiteral("\\A[a-z0-9][a-z0-9@+_.-]{0,63}\\z"));
            const QString name = result.value(QStringLiteral("package")).toString();
            if (result.size() != 2 || !safe.match(name).hasMatch()) { failClosed(); return; }
            clearChat(); m_installPackage = name; emit installPackageChanged();
            setState(QStringLiteral("install_review")); return;
        }
        if (status.startsWith(QStringLiteral("chat_")) || status == QStringLiteral("reply")) {
            if (epoch != m_chatEpoch) { setState(QStringLiteral("idle")); return; }
            const QString replyKey = status == QStringLiteral("reply") ? QStringLiteral("preview") : QStringLiteral("content");
            if ((status == QStringLiteral("chat_reply") || status == QStringLiteral("reply")) && result.size() == 2 && result.value(replyKey).isString()) {
                const QString content = result.value(replyKey).toString();
                if (content.trimmed().isEmpty() || content.toUtf8().size() > 8192 || content.contains(QChar::Null)) { failClosed(); return; }
                m_chatReplyVerified = false; m_chatReply = content;
                m_chatHistory.append(QJsonObject{{QStringLiteral("role"), QStringLiteral("user")}, {QStringLiteral("content"), prompt}});
                m_chatHistory.append(QJsonObject{{QStringLiteral("role"), QStringLiteral("assistant")}, {QStringLiteral("content"), content}});
                while (m_chatHistory.size() > 4) m_chatHistory.removeFirst();
                int total = 0;
                for (const auto &message : m_chatHistory) total += message.toObject().value(QStringLiteral("content")).toString().toUtf8().size();
                while (total > 8192 && m_chatHistory.size() >= 2) {
                    for (int i = 0; i < 2; ++i) { total -= m_chatHistory.first().toObject().value(QStringLiteral("content")).toString().toUtf8().size(); m_chatHistory.removeFirst(); }
                }
                emit chatReplyChanged(); setState(QStringLiteral("chat_complete")); return;
            }
            if (result.size() != 1) { failClosed(); return; }
            if (status == QStringLiteral("chat_busy")) { failClosed(QStringLiteral("Blossom is answering another question. Please try again.")); return; }
            if (status == QStringLiteral("chat_unavailable")) { failClosed(QStringLiteral("Local chat is unavailable. The local model must be running. Nothing was changed.")); return; }
            failClosed(QStringLiteral("Blossom could not answer that question. Nothing was changed.")); return;
        }
        clearChat();
        handleOutcome(reply.value());
    });
}

void BlossomBroker::reviewPackageInstall() {
    if ((m_installPackage.isEmpty() && m_installQuery.isEmpty()) || m_state != QStringLiteral("install_review")) return;
    QDBusInterface desktop(QStringLiteral("org.blossomos.Desktop1"), QStringLiteral("/org/blossomos/Desktop1"), QStringLiteral("org.blossomos.Desktop1"), QDBusConnection::sessionBus());
    desktop.setTimeout(6000);
    const bool removing = m_removeRequest;
    const bool searching = !m_installQuery.isEmpty();
    const QString name = searching ? m_installQuery : m_installPackage;
    clearChat();
    auto *watcher = new QDBusPendingCallWatcher(desktop.asyncCall(removing ? QStringLiteral("ReviewRemovalRequest1") : searching ? QStringLiteral("ReviewSoftwareRequest1") : QStringLiteral("ReviewPackageInstall1"), name), this);
    const quint64 generation = m_serviceGeneration;
    setState(QStringLiteral("requesting"));
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, generation] {
        const QDBusPendingReply<bool> reply = *watcher; watcher->deleteLater();
        if (generation != m_serviceGeneration) { failClosed(); return; }
        if (reply.isError() || !reply.value()) { failClosed(QStringLiteral("The reviewed package installer is unavailable. Nothing was installed.")); return; }
        setState(QStringLiteral("idle"));
    });
}

void BlossomBroker::requestAgentTurn(const QString &prompt) {
    if (m_state == QStringLiteral("requesting") || m_state == QStringLiteral("waiting") ||
        m_state == QStringLiteral("submitting") || m_state == QStringLiteral("cancelling")) {
        return;
    }
    const QByteArray promptBytes = prompt.toUtf8();
    if (promptBytes.isEmpty() || promptBytes.size() > MaxAgentPromptBytes ||
        prompt.contains(QChar::Null)) {
        failClosed();
        return;
    }
    const QJsonObject request{{QStringLiteral("version"), ProtocolVersion},
                              {QStringLiteral("prompt"), prompt}};
    const quint64 generation = m_serviceGeneration;
    auto interface = fixedInterface();
    auto *watcher = new QDBusPendingCallWatcher(
        interface.asyncCall(QStringLiteral("StartAgentTurn1"),
                            QJsonDocument(request).toJson(QJsonDocument::Compact)), this);
    setState(QStringLiteral("requesting"));
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, generation] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (generation != m_serviceGeneration) {
            failClosed();
            return;
        }
        if (reply.isError()) {
            if (reply.error().type() == QDBusError::InvalidArgs) {
                failClosed(QStringLiteral("The direct create request has an invalid file name or content."));
            } else {
                failClosed();
            }
            return;
        }
        handleOutcome(reply.value());
    });
}

void BlossomBroker::undoLatestCreate() {
    if (!m_canUndo || m_state == QStringLiteral("waiting") || m_state == QStringLiteral("submitting") || m_state == QStringLiteral("requesting")) return;
    m_canUndo = false;
    const quint64 generation = m_serviceGeneration;
    auto interface = fixedInterface();
    interface.setTimeout(600000);
    auto *watcher = new QDBusPendingCallWatcher(interface.asyncCall(QStringLiteral("UndoLatestCreate1"), QVariant::fromValue(ProtocolVersion)), this);
    setState(QStringLiteral("submitting"));
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, generation] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (generation != m_serviceGeneration || reply.isError()) { failClosed(QStringLiteral("Undo is unavailable in this session.")); return; }
        bool ok = false;
        const auto object = boundedObject(reply.value(), &ok);
        if (!ok || object.value(QStringLiteral("version")).toInt() != ProtocolVersion) { failClosed(); return; }
        if (object.value(QStringLiteral("status")) == QStringLiteral("undone")) { clearFailureReason(); setState(QStringLiteral("undone")); refreshActivity(); }
        else { failClosed(object.value(QStringLiteral("reason")).toString()); }
    });
}

void BlossomBroker::approveOnce() { submitDecision(QStringLiteral("approve_once")); }
void BlossomBroker::deny() { submitDecision(QStringLiteral("deny")); }

void BlossomBroker::submitDecision(const QString &decision) {
    if (m_state != QStringLiteral("waiting") ||
        (decision != QStringLiteral("approve_once") && decision != QStringLiteral("deny"))) {
        return;
    }
    const QJsonObject request{{QStringLiteral("kind"), QStringLiteral("submit_decision")},
                              {QStringLiteral("version"), ProtocolVersion},
                              {QStringLiteral("request_id"), m_preview.value(QStringLiteral("request_id")).toString()},
                              {QStringLiteral("preview_sha256"), m_preview.value(QStringLiteral("preview_sha256")).toString()},
                              {QStringLiteral("decision"), decision}};
    const quint64 generation = m_serviceGeneration;
    auto interface = fixedInterface();
    if (m_preview.value(QStringLiteral("operation")).toString() == QStringLiteral("files.plan:apply")) interface.setTimeout(600000);
    auto *watcher = new QDBusPendingCallWatcher(
        interface.asyncCall(QStringLiteral("SubmitDecision1"), QJsonDocument(request).toJson(QJsonDocument::Compact)), this);
    clearFailureReason();
    setState(QStringLiteral("submitting"));
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, generation] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (generation != m_serviceGeneration) {
            failClosed();
            return;
        }
        if (reply.isError()) {
            failClosed(decisionFailureReason(reply.error()));
            refreshActivity();
            return;
        }
        handleOutcome(reply.value());
    });
}

void BlossomBroker::cancelPending() {
    if (m_state != QStringLiteral("waiting")) {
        return;
    }
    const QJsonObject request{{QStringLiteral("kind"), QStringLiteral("cancel_pending")},
                              {QStringLiteral("version"), ProtocolVersion},
                              {QStringLiteral("request_id"), m_preview.value(QStringLiteral("request_id")).toString()},
                              {QStringLiteral("preview_sha256"), m_preview.value(QStringLiteral("preview_sha256")).toString()}};
    const quint64 generation = m_serviceGeneration;
    auto interface = fixedInterface();
    auto *watcher = new QDBusPendingCallWatcher(
        interface.asyncCall(QStringLiteral("CancelPending1"), QJsonDocument(request).toJson(QJsonDocument::Compact)), this);
    setState(QStringLiteral("cancelling"));
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, generation] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (generation != m_serviceGeneration) {
            failClosed();
            return;
        }
        if (reply.isError()) {
            failClosed();
            return;
        }
        handleOutcome(reply.value());
    });
}

void BlossomBroker::refreshActivity(qulonglong afterSequence, bool hasCursor) {
    const quint64 generation = m_serviceGeneration;
    const quint64 activityGeneration = ++m_activityGeneration;
    auto interface = fixedInterface();
    auto *watcher = new QDBusPendingCallWatcher(
        interface.asyncCall(QStringLiteral("ReadActivity1"), QVariant::fromValue(ProtocolVersion), hasCursor,
                            QVariant::fromValue(afterSequence), QVariant::fromValue(ActivityLimit)), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this,
            [this, watcher, generation, activityGeneration] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (generation != m_serviceGeneration) {
            failClosed();
            return;
        }
        if (activityGeneration != m_activityGeneration) {
            return;
        }
        if (reply.isError() || reply.value().size() > MaxReplyBytes) {
            failClosed();
            return;
        }
        QJsonParseError error;
        const auto document = QJsonDocument::fromJson(reply.value(), &error);
        if (error.error != QJsonParseError::NoError || !document.isArray()) {
            failClosed();
            return;
        }
        m_activity = document.array().toVariantList();
        emit activityChanged();
    });
}

void BlossomBroker::refreshBattery() {
    const quint64 generation = m_serviceGeneration;
    const quint64 batteryGeneration = ++m_batteryGeneration;
    auto interface = fixedInterface();
    auto *watcher = new QDBusPendingCallWatcher(
        interface.asyncCall(QStringLiteral("ReadBatterySummary1"), QVariant::fromValue(ProtocolVersion)), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this,
            [this, watcher, generation, batteryGeneration] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (generation != m_serviceGeneration) {
            failClosed();
            return;
        }
        if (batteryGeneration != m_batteryGeneration) return;
        bool parsed = false;
        const auto object = boundedObject(reply.value(), &parsed);
        const auto status = object.value(QStringLiteral("status")).toString();
        const auto state = object.value(QStringLiteral("state")).toString();
        const auto percentage = object.value(QStringLiteral("percentage"));
        const auto expires = object.value(QStringLiteral("expires_at_ms"));
        const bool present = status == QStringLiteral("present");
        const bool absent = status == QStringLiteral("absent");
        const bool validState = state == QStringLiteral("charging") ||
            state == QStringLiteral("discharging") || state == QStringLiteral("full") ||
            state == QStringLiteral("not_charging") || state == QStringLiteral("unknown");
        const qint64 now = QDateTime::currentMSecsSinceEpoch();
        bool validExpiry = false;
        const qulonglong expiresAt = expires.toVariant().toULongLong(&validExpiry);
        const qulonglong remaining = now >= 0 && expiresAt > static_cast<qulonglong>(now)
            ? expiresAt - static_cast<qulonglong>(now) : 0;
        const bool exactShape = object.size() == (present ? 5 : 3);
        if (reply.isError() || !parsed || !validExpiry || !exactShape ||
            object.value(QStringLiteral("version")).toInt() != ProtocolVersion ||
            (!present && !absent) || (present && (!percentage.isDouble() ||
            percentage.toInt() < 0 || percentage.toInt() > 100 || !validState)) ||
            (absent && (object.contains(QStringLiteral("percentage")) || object.contains(QStringLiteral("state")))) ||
            remaining == 0 || remaining > MaxBatteryLifetimeMs) {
            clearBattery();
            return;
        }
        m_battery = object.toVariantMap();
        emit batteryChanged();
        m_batteryExpiryTimer.start(std::chrono::milliseconds(remaining + 1));
    });
}

void BlossomBroker::refreshNetwork() {
    const quint64 generation = m_serviceGeneration;
    const quint64 networkGeneration = ++m_networkGeneration;
    auto interface = fixedInterface();
    auto *watcher = new QDBusPendingCallWatcher(
        interface.asyncCall(QStringLiteral("ReadNetworkConnectivity1"),
                            QVariant::fromValue(ProtocolVersion)), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this,
            [this, watcher, generation, networkGeneration] {
        const QDBusPendingReply<QByteArray> reply = *watcher;
        watcher->deleteLater();
        if (generation != m_serviceGeneration) {
            failClosed();
            return;
        }
        if (networkGeneration != m_networkGeneration) return;
        bool parsed = false;
        const auto object = boundedObject(reply.value(), &parsed);
        const auto connectivity = object.value(QStringLiteral("connectivity")).toString();
        const auto expires = object.value(QStringLiteral("expires_at_ms"));
        const bool validConnectivity = connectivity == QStringLiteral("offline") ||
            connectivity == QStringLiteral("local") || connectivity == QStringLiteral("limited") ||
            connectivity == QStringLiteral("online") || connectivity == QStringLiteral("unknown");
        const qint64 now = QDateTime::currentMSecsSinceEpoch();
        bool validExpiry = false;
        const qulonglong expiresAt = expires.toVariant().toULongLong(&validExpiry);
        const qulonglong remaining = now >= 0 && expiresAt > static_cast<qulonglong>(now)
            ? expiresAt - static_cast<qulonglong>(now) : 0;
        if (reply.isError() || !parsed || !validExpiry || object.size() != 3 ||
            object.value(QStringLiteral("version")).toInt() != ProtocolVersion ||
            !validConnectivity || remaining == 0 || remaining > MaxNetworkLifetimeMs) {
            clearNetwork();
            return;
        }
        m_network = object.toVariantMap();
        emit networkChanged();
        m_networkExpiryTimer.start(std::chrono::milliseconds(remaining + 1));
    });
}

void BlossomBroker::handleOutcome(const QByteArray &bytes) {
    bool ok = false;
    const auto object = boundedObject(bytes, &ok);
    if (!ok) {
        failClosed();
        return;
    }
    const auto status = object.value(QStringLiteral("status")).toString();
    if ((status == QStringLiteral("reply") || status == QStringLiteral("read_reply")) && object.size() == 2 && object.value(QStringLiteral("preview")).isString()) {
        const QString content = object.value(QStringLiteral("preview")).toString();
        if (content.trimmed().isEmpty() || content.toUtf8().size() > 8192 || content.contains(QChar::Null)) { failClosed(); return; }
        m_preview.clear(); emit previewChanged(); clearFailureReason();
        m_chatReplyVerified = status == QStringLiteral("read_reply"); m_chatReply = content; emit chatReplyChanged(); setState(QStringLiteral("chat_complete")); refreshActivity(); return;
    }
    if (status == QStringLiteral("folder_plan") && object.value(QStringLiteral("preview")).isObject()) {
        const auto result = object.value(QStringLiteral("preview")).toObject();
        const int done = result.value(QStringLiteral("completed")).toInt(-1);
        const int total = result.value(QStringLiteral("total")).toInt(-1);
        if (total < 1 || total > 50 || done < 0 || done > total || !result.value(QStringLiteral("undo_available")).isBool()) { failClosed(); return; }
        m_canUndo = result.value(QStringLiteral("undo_available")).toBool();
        const bool complete = done == total && result.value(QStringLiteral("reason")).isNull();
        m_chatReplyVerified = true;
        m_chatReply = complete ? QStringLiteral("%1 of %2 file-plan steps completed and verified.").arg(done).arg(total)
                              : QStringLiteral("%1 of %2 steps completed. Stopped at step %3: %4. Only completed steps are available to Undo.").arg(done).arg(total).arg(result.value(QStringLiteral("stopped")).toInt()).arg(result.value(QStringLiteral("reason")).toString());
        if (result.value(QStringLiteral("uncertain_step")).isDouble()) m_chatReply += QStringLiteral(" Step %1 may have changed files without verified completion; recovery is required.").arg(result.value(QStringLiteral("uncertain_step")).toInt());
        m_preview.clear(); emit previewChanged(); emit chatReplyChanged(); clearFailureReason(); setState(QStringLiteral("plan_complete")); refreshActivity(); return;
    }
    if (status == QStringLiteral("awaiting_approval") && object.value(QStringLiteral("preview")).isObject()) {
        clearFailureReason();
        m_preview = object.value(QStringLiteral("preview")).toObject().toVariantMap();
        emit previewChanged();
        setState(QStringLiteral("waiting"));
        armExpiryTimer();
        refreshActivity();
        return;
    }
    if (status == QStringLiteral("denied") || status == QStringLiteral("cancelled") ||
        status == QStringLiteral("expired") ||
        status == QStringLiteral("verified") || status == QStringLiteral("verification_failed") ||
        status == QStringLiteral("unsupported") || status == QStringLiteral("model_failed")) {
        if (status == QStringLiteral("verified") && m_preview.value(QStringLiteral("operation")).toString() == QStringLiteral("files.write:create")) m_canUndo = true;
        // This fixed command's independent verifier accepts only Linux from uname -s.
        if (status == QStringLiteral("verified") && m_preview.value(QStringLiteral("operation")).toString() == QStringLiteral("system.uname")) {
            m_chatReplyVerified = true; m_chatReply = QStringLiteral("Kernel operating-system name: Linux"); emit chatReplyChanged();
        }
        m_preview.clear();
        emit previewChanged();
        clearFailureReason();
        setState(status);
        refreshActivity();
        return;
    }
    failClosed();
}

void BlossomBroker::failClosed(const QString &reason) {
    m_canUndo = false;
    clearChat();
    m_expiryTimer.stop();
    m_preview.clear();
    emit previewChanged();
    const QString boundedReason = boundedFailureReason(reason);
    const QString visibleReason = boundedReason.isEmpty()
        ? QStringLiteral("The request was rejected or the local service became unavailable.")
        : boundedReason;
    if (m_failureReason != visibleReason) {
        m_failureReason = visibleReason;
        emit failureReasonChanged();
    }
    clearBattery();
    clearNetwork();
    setState(QStringLiteral("unavailable"));
}

void BlossomBroker::clearFailureReason() {
    if (m_failureReason.isEmpty()) {
        return;
    }
    m_failureReason.clear();
    emit failureReasonChanged();
}

void BlossomBroker::clearBattery() {
    m_batteryExpiryTimer.stop();
    const QVariantMap unavailable{{QStringLiteral("status"), QStringLiteral("unavailable")}};
    if (m_battery == unavailable) return;
    m_battery = unavailable;
    emit batteryChanged();
}

void BlossomBroker::clearNetwork() {
    m_networkExpiryTimer.stop();
    const QVariantMap unavailable{{QStringLiteral("connectivity"), QStringLiteral("unavailable")}};
    if (m_network == unavailable) return;
    m_network = unavailable;
    emit networkChanged();
}

void BlossomBroker::clearQuickStatus() {
    const QVariantMap unavailable{{QStringLiteral("network"), QStringLiteral("unavailable")},
                                  {QStringLiteral("volume_percent"), -1},
                                  {QStringLiteral("muted"), false},
                                  {QStringLiteral("bluetooth"), QStringLiteral("unavailable")}};
    if (m_quickStatus != unavailable) {
        m_quickStatus = unavailable;
        emit quickStatusChanged();
    }
}

void BlossomBroker::setState(const QString &value) {
    if (m_state == value) {
        return;
    }
    m_state = value;
    if (value != QStringLiteral("waiting")) {
        m_expiryTimer.stop();
    }
    emit stateChanged();
}

void BlossomBroker::armExpiryTimer() {
    bool valid = false;
    const qulonglong expiresAt =
        m_preview.value(QStringLiteral("expires_at_ms")).toULongLong(&valid);
    if (!valid) {
        failClosed();
        return;
    }
    const qint64 now = QDateTime::currentMSecsSinceEpoch();
    if (now < 0) {
        failClosed();
        return;
    }
    const qulonglong remaining = expiresAt > static_cast<qulonglong>(now)
        ? expiresAt - static_cast<qulonglong>(now)
        : 0;
    if (remaining > MaxApprovalDelayMs) {
        failClosed();
        return;
    }
    // The service treats now == expires_at as still valid, so cross the
    // boundary by one millisecond and let the service authoritatively expire it.
    const qint64 delay = static_cast<qint64>(remaining + 1);
    m_expiryTimer.start(std::chrono::milliseconds(delay));
}
