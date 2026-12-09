// Run on an isolated session bus with the real Blossom service already running.
// This test only requests previews, denies and cancels; it never approves.
#include "blossombroker.h"
#include <QCoreApplication>
#include <QDBusMetaType>
#include <QEventLoop>
#include <QTimer>
#include <cstdio>

template <typename Start, typename Check>
bool observe(BlossomBroker &broker, Start start, Check check) {
    QEventLoop loop;
    QTimer timeout;
    timeout.setSingleShot(true);
    QObject::connect(&timeout, &QTimer::timeout, &loop, &QEventLoop::quit);
    QObject::connect(&broker, &BlossomBroker::stateChanged, &loop, [&] {
        if (check() || broker.state() == "unavailable") loop.quit();
    });
    QObject::connect(&broker, &BlossomBroker::activityChanged, &loop, [&] {
        if (check()) loop.quit();
    });
    start();
    timeout.start(5000);
    loop.exec();
    return check();
}

template <typename Start, typename Check>
bool observeCommand(BlossomBroker &broker, Start start, Check check) {
    QEventLoop loop;
    QTimer timeout;
    timeout.setSingleShot(true);
    QObject::connect(&timeout, &QTimer::timeout, &loop, &QEventLoop::quit);
    QObject::connect(&broker, &BlossomBroker::commandRowsChanged, &loop, [&] {
        if (check()) loop.quit();
    });
    QObject::connect(&broker, &BlossomBroker::commandStateChanged, &loop, [&] {
        if (check()) loop.quit();
    });
    start();
    timeout.start(5000);
    loop.exec();
    return check();
}

template <typename Start>
bool readCatalogue(BlossomBroker &broker, Start start) {
    QEventLoop loop;
    QTimer timeout;
    timeout.setSingleShot(true);
    QObject::connect(&timeout, &QTimer::timeout, &loop, &QEventLoop::quit);
    QObject::connect(&broker, &BlossomBroker::applicationStatusChanged, &loop, [&] {
        if (broker.applicationState() == "ready" || broker.applicationState() == "error") loop.quit();
    });
    start();
    timeout.start(5000);
    loop.exec();
    return broker.applicationState() == "ready";
}

int main(int argc, char **argv) {
    QCoreApplication app(argc, argv);
    const auto exact = QVariant::fromValue(quint16(1));
    const auto promoted = QVariant(quint16(1));
    if (QByteArray(QDBusMetaType::typeToSignature(exact.metaType())) != "q") return 1;
    std::printf("Qt implicit signature: %s; explicit signature: q\n",
                QDBusMetaType::typeToSignature(promoted.metaType()));
    BlossomBroker broker;
    if (!observeCommand(broker, [&] { broker.queryCommandBar(QStringLiteral("fixture")); }, [&] {
            return broker.commandState() == "ready" && broker.commandRows().size() == 1;
        })) return 12;
    const auto commandRow = broker.commandRows().first().toMap();
    if (commandRow.value(QStringLiteral("kind")) != QStringLiteral("unsupported") ||
        !commandRow.value(QStringLiteral("title")).toString().contains(QStringLiteral("disabled")) ||
        commandRow.value(QStringLiteral("id")).toString().size() != 32 ||
        commandRow.value(QStringLiteral("badges")).toList().size() != 1) return 13;
    if (!observeCommand(broker, [&] { broker.queryCommandSuggestions(); }, [&] {
            return broker.commandState() == "ready" && !broker.commandRows().isEmpty();
        })) return 14;
    if (broker.commandRows().first().toMap().value(QStringLiteral("kind")) !=
        QStringLiteral("application")) return 15;
    if (!readCatalogue(broker, [&] { broker.searchApplications(QString()); }) ||
        broker.applicationRows().isEmpty()) return 16;
    const auto application = broker.applicationRows().first().toMap();
    if (application.size() != 4 || application.value("name").toString().isEmpty() ||
        application.value("id").toString().size() != 32 ||
        !application.contains("icon") || !application.contains("origin")) return 17;
    // Superseding a live search immediately drops its launch IDs. A reply to the
    // first search must never resurrect rows after filtering or closing the panel.
    if (!readCatalogue(broker, [&] {
        broker.searchApplications(application.value("name").toString());
        broker.searchApplications(QStringLiteral("blossom-no-app-catalogue-test-83ad"));
    }) || !broker.applicationRows().isEmpty()) return 18;
    broker.activateApplication(application.value("id").toString());
    if (broker.applicationState() != "ready") return 19;
    broker.closeApplications();
    if (broker.applicationState() != "closed" || !broker.applicationRows().isEmpty()) return 20;
    bool activityReceived = false;
    QObject::connect(&broker, &BlossomBroker::activityChanged, &app, [&] { activityReceived = true; });
    if (!observe(broker, [&] { broker.refreshActivity(); }, [&] { return activityReceived; })) return 2;
    if (!observe(broker, [&] { broker.requestAgentTurn(QStringLiteral("fixture qualification")); },
                 [&] { return broker.state() == "unavailable"; })) return 11;
    if (!observe(broker, [&] { broker.requestSystemUname(); }, [&] { return broker.state() == "waiting"; })) return 3;
    if (!observe(broker, [&] { broker.deny(); }, [&] { return broker.state() == "denied"; })) return 4;
    const auto deniedActivityCount = broker.activity().size();
    if (!observe(broker, [] {}, [&] { return broker.activity().size() > deniedActivityCount; })) return 7;
    if (broker.state() != "denied") return 8;
    if (!observe(broker, [&] { broker.requestSystemUname(); }, [&] { return broker.state() == "waiting"; })) return 5;
    if (!observe(broker, [&] { broker.cancelPending(); }, [&] { return broker.state() == "cancelled"; })) return 6;
    const auto cancelledActivityCount = broker.activity().size();
    if (!observe(broker, [] {}, [&] { return broker.activity().size() > cancelledActivityCount; })) return 9;
    if (broker.state() != "cancelled") return 10;
    std::puts("Real Qt/Rust bus: application catalogue search, superseded rows, opaque command rows, bounded agent request, fail-closed unavailable model, activity, preview, denial, cancellation and post-decision refresh passed; no approval sent.");
    return 0;
}
