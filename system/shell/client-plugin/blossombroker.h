#pragma once

#include <QObject>
#include <QJsonArray>
#include <QDBusPendingCall>
#include <QDBusServiceWatcher>
#include <QQmlEngine>
#include <QTimer>
#include <QVariantList>
#include <QVariantMap>

class BlossomBroker final : public QObject {
    Q_OBJECT
    QML_ELEMENT
    QML_SINGLETON
    Q_PROPERTY(bool canUndo READ canUndo NOTIFY stateChanged FINAL)
    Q_PROPERTY(QString state READ state NOTIFY stateChanged FINAL)
    Q_PROPERTY(QString installQuery READ installQuery NOTIFY installPackageChanged FINAL)
    Q_PROPERTY(QString installPackage READ installPackage NOTIFY installPackageChanged FINAL)
    Q_PROPERTY(QString chatReply READ chatReply NOTIFY chatReplyChanged FINAL)
    Q_PROPERTY(bool chatReplyVerified READ chatReplyVerified NOTIFY chatReplyChanged FINAL)
    Q_PROPERTY(QVariantMap preview READ preview NOTIFY previewChanged FINAL)
    Q_PROPERTY(QVariantList activity READ activity NOTIFY activityChanged FINAL)
    Q_PROPERTY(QVariantMap battery READ battery NOTIFY batteryChanged FINAL)
    Q_PROPERTY(QVariantMap network READ network NOTIFY networkChanged FINAL)
    Q_PROPERTY(QVariantMap clockPreferences READ clockPreferences NOTIFY clockPreferencesChanged FINAL)
    Q_PROPERTY(QString clockStatus READ clockStatus NOTIFY clockStatusChanged FINAL)
    Q_PROPERTY(QVariantMap quickStatus READ quickStatus NOTIFY quickStatusChanged FINAL)
    Q_PROPERTY(QString desktopMessage READ desktopMessage NOTIFY desktopMessageChanged FINAL)
    Q_PROPERTY(QString failureReason READ failureReason NOTIFY failureReasonChanged FINAL)
    Q_PROPERTY(QVariantList commandRows READ commandRows NOTIFY commandRowsChanged FINAL)
    Q_PROPERTY(QString commandState READ commandState NOTIFY commandStateChanged FINAL)
    Q_PROPERTY(QString commandMessage READ commandMessage NOTIFY commandMessageChanged FINAL)
    Q_PROPERTY(QVariantList applicationRows READ applicationRows NOTIFY applicationRowsChanged FINAL)
    Q_PROPERTY(QString applicationState READ applicationState NOTIFY applicationStatusChanged FINAL)
    Q_PROPERTY(QString applicationMessage READ applicationMessage NOTIFY applicationStatusChanged FINAL)
    Q_PROPERTY(bool onboardingRequired READ onboardingRequired NOTIFY onboardingRequiredChanged FINAL)
    Q_PROPERTY(bool liveEnvironment READ liveEnvironment CONSTANT FINAL)

public:
    explicit BlossomBroker(QObject *parent = nullptr);

    [[nodiscard]] QString state() const;
    [[nodiscard]] QVariantMap preview() const;
    [[nodiscard]] QVariantList activity() const;
    [[nodiscard]] QVariantMap battery() const;
    [[nodiscard]] QVariantMap network() const;
    [[nodiscard]] QVariantMap quickStatus() const;
    [[nodiscard]] bool liveEnvironment() const;
    [[nodiscard]] QString desktopMessage() const;
    [[nodiscard]] QString failureReason() const;
    [[nodiscard]] bool onboardingRequired() const;
    [[nodiscard]] QVariantList commandRows() const;
    [[nodiscard]] QString commandState() const;
    [[nodiscard]] QString commandMessage() const;

    Q_INVOKABLE void requestSystemUname();
    [[nodiscard]] QString chatReply() const { return m_chatReply; }
    [[nodiscard]] bool chatReplyVerified() const { return m_chatReplyVerified; }
    Q_INVOKABLE void askBlossom(const QString &prompt);
    Q_INVOKABLE void clearChat();
    [[nodiscard]] QString installQuery() const { return m_installQuery; }
    [[nodiscard]] QString installPackage() const { return m_installPackage; }
    Q_INVOKABLE void reviewPackageInstall();
    [[nodiscard]] bool canUndo() const { return m_canUndo; }
    Q_INVOKABLE void undoLatestCreate();
    Q_INVOKABLE void requestAgentTurn(const QString &prompt);
    Q_INVOKABLE void queryCommandBar(const QString &query);
    Q_INVOKABLE void queryCommandSuggestions();
    Q_INVOKABLE void activateCommandRow(const QString &rowId);
    [[nodiscard]] QVariantList applicationRows() const { return m_applicationRows; }
    [[nodiscard]] QString applicationState() const { return m_applicationState; }
    [[nodiscard]] QString applicationMessage() const { return m_applicationMessage; }
    Q_INVOKABLE void searchApplications(const QString &query);
    Q_INVOKABLE void closeApplications();
    Q_INVOKABLE void activateApplication(const QString &rowId);
    Q_INVOKABLE void approveOnce();
    Q_INVOKABLE void deny();
    Q_INVOKABLE void cancelPending();
    Q_INVOKABLE void refreshActivity(qulonglong afterSequence = 0, bool hasCursor = false);
    Q_INVOKABLE void refreshBattery();
    Q_INVOKABLE void refreshNetwork();
    [[nodiscard]] QVariantMap clockPreferences() const { return m_clockPreferences; }
    [[nodiscard]] QString clockStatus() const { return m_clockStatus; }
    Q_INVOKABLE void setClockPreferences(const QString &timeFormat, const QString &dateFormat);
    Q_INVOKABLE void refreshQuickStatus();
    Q_INVOKABLE void openTerminal();
    Q_INVOKABLE void openInstaller();
    Q_INVOKABLE void openFiles();
    Q_INVOKABLE void openBrowser();
    Q_INVOKABLE void openEditor();
    Q_INVOKABLE void openSettings();
    Q_INVOKABLE void openNetworkSettings();
    Q_INVOKABLE void openAudioSettings();
    Q_INVOKABLE void openBluetoothSettings();
    Q_INVOKABLE void toggleAudioMute();
    Q_INVOKABLE void lowerVolume();
    Q_INVOKABLE void setOutputVolume(int percent);
    Q_INVOKABLE void raiseVolume();
    Q_INVOKABLE void toggleDoNotDisturb();
    Q_INVOKABLE void lockScreen();
    Q_INVOKABLE void logOut();
    Q_INVOKABLE void restartSystem();
    Q_INVOKABLE void powerOff();
    Q_INVOKABLE void refreshOnboarding();
    Q_INVOKABLE void dismissOnboarding();

signals:
    void stateChanged();
    void chatReplyChanged();
    void installPackageChanged();
    void previewChanged();
    void activityChanged();
    void batteryChanged();
    void networkChanged();
    void clockPreferencesChanged();
    void clockStatusChanged();
    void quickStatusChanged();
    void desktopMessageChanged();
    void failureReasonChanged();
    void onboardingRequiredChanged();
    void applicationRowsChanged();
    void applicationStatusChanged();
    void applicationLaunched();
    void workspaceTextReady(const QString &name, const QString &content);
    void commandRowsChanged();
    void commandStateChanged();
    void commandMessageChanged();

private slots:
    void refreshClockPreferences();

private:
    void fetchApplications();
    void finishApplicationCall(quint64 revision);
    void invalidateApplicationRows();
    void applicationServiceLost();
    void setApplicationStatus(const QString &state, const QString &message = {});
    void launchDesktop(const QString &action);
    void armExpiryTimer();
    void submitDecision(const QString &decision);
    void handleOutcome(const QByteArray &bytes);
    void failClosed(const QString &reason = QString());
    void clearFailureReason();
    void clearBattery();
    void clearNetwork();
    void clearQuickStatus();
    void setState(const QString &value);
    void setCommandState(const QString &state, const QString &message = QString());
    void watchCommandRows(const QDBusPendingCall &call, quint64 commandGeneration);

    bool m_canUndo = false;
    QString m_chatReply;
    bool m_chatReplyVerified = false;
    QString m_installPackage;
    QString m_installQuery;
    bool m_removeRequest = false;
    Q_PROPERTY(bool removeRequest READ removeRequest NOTIFY installPackageChanged FINAL)
public:
    bool removeRequest() const { return m_removeRequest; }
private:
    QJsonArray m_chatHistory;
    quint64 m_chatEpoch = 0;
    QString m_state = QStringLiteral("idle");
    QVariantMap m_preview;
    QVariantList m_activity;
    QVariantMap m_battery{{QStringLiteral("status"), QStringLiteral("unavailable")}};
    QVariantMap m_network{{QStringLiteral("connectivity"), QStringLiteral("unavailable")}};
    QVariantMap m_clockPreferences;
    QString m_clockStatus;
    void writeClockPreferences();
    bool m_clockWritePending = false;
    quint64 m_clockRevision = 0;
    QVariantMap m_quickStatus{{QStringLiteral("network"), QStringLiteral("unavailable")},
                              {QStringLiteral("volume_percent"), -1},
                              {QStringLiteral("muted"), false},
                              {QStringLiteral("bluetooth"), QStringLiteral("unavailable")}};
    QString m_desktopMessage;
    QString m_failureReason;
    QVariantList m_commandRows;
    QString m_commandState = QStringLiteral("idle");
    QString m_commandMessage;
    QVariantList m_applicationRows;
    QString m_applicationState = QStringLiteral("closed");
    QString m_applicationMessage;
    QString m_applicationQuery;
    QString m_catalogueGeneration;
    QString m_queuedApplication;
    QString m_applicationLaunchNotice;
    quint64 m_applicationRevision = 0;
    bool m_applicationsOpen = false;
    bool m_applicationCallPending = false;
    QTimer m_applicationTimer;
    bool m_onboardingRequired = true;
    QDBusServiceWatcher m_serviceWatcher;
    QTimer m_expiryTimer;
    QTimer m_batteryExpiryTimer;
    QTimer m_networkExpiryTimer;
    QTimer m_quickStatusTimer;
    quint64 m_serviceGeneration = 0;
    quint64 m_activityGeneration = 0;
    quint64 m_batteryGeneration = 0;
    quint64 m_networkGeneration = 0;
    quint64 m_quickStatusGeneration = 0;
    quint64 m_commandGeneration = 0;
};
