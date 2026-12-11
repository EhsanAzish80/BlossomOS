#include <QApplication>
#include <QQmlApplicationEngine>
#include <QQmlComponent>
#include <QQuickWindow>
#include <QTest>
#include <QVariantMap>
#include <cstdio>

static QObject *broker = nullptr;
int main(int argc, char **argv) {
    QApplication app(argc, argv);
    app.setQuitOnLastWindowClosed(false);
    if (argc != 2) return 2;
    qmlRegisterSingletonType<QObject>("Test.Blossom", 1, 0, "BlossomBroker",
        [](QQmlEngine *engine, QJSEngine *) -> QObject * {
            QQmlComponent stub(engine);
            stub.setData(R"(import QtQml
QtObject { property string state: "idle"; property string failureReason: ""; property int requests: 0; property var preview: ({destination: "/home/blossom/Workspace/test.txt", content: "hi", content_bytes: 2, proposal_source: "parsed_directly", user_request: "create test.txt containing hi"}); function requestAgentTurn(text) { requests++ } function deny() { state = "cancelled" } function approveOnce() { state = "submitting" } })", QUrl());
            broker = stub.create();
            return broker;
        });
    QQmlApplicationEngine engine;
    engine.load(QUrl::fromLocalFile(QString::fromLocal8Bit(argv[1])));
    if (engine.rootObjects().isEmpty()) return 3;
    auto *bar = qobject_cast<QQuickWindow *>(engine.rootObjects().first());
    if (!bar) return 4;
    QTest::qWait(80);
    if (!broker) return 5;
    auto check = [](bool condition, const char *message) {
        if (!condition) { std::fprintf(stderr, "FAIL: %s\n", message); std::exit(1); }
    };
    check(bar->isVisible(), "bar opens");
    QQuickWindow other;
    other.show(); other.requestActivate();
    QTest::qWait(250);
    check(!bar->isVisible(), "focus loss dismisses bar");
    QMetaObject::invokeMethod(bar, "showBar"); QTest::qWait(80);
    check(bar->isVisible(), "activation reopens existing bar");
    auto *input = bar->findChild<QObject *>("requestInput");
    check(input != nullptr, "request input exists");
    input->setProperty("text", "create test.txt containing hi");
    broker->setProperty("state", "waiting"); QTest::qWait(30);
    check(bar->isVisible(), "approval stays beneath search field");
    QMetaObject::invokeMethod(bar, "showBar"); QTest::qWait(30);
    check(bar->isVisible(), "activation does not replace pending card");
    auto *card = bar->findChild<QObject *>("compactApprovalCard");
    check(card != nullptr, "compact card exists");
    const QString fullContent(4096, QLatin1Char('x'));
    const QString fullName(60, QLatin1Char('a'));
    broker->setProperty("preview", QVariantMap{{"destination", "/home/blossom/Workspace/" + fullName + ".txt"}, {"content", fullContent}, {"content_bytes", 4096}, {"proposal_source", "parsed_directly"}, {"user_request", "original"}});
    QTest::qWait(80);
    bool complete = false;
    for (auto *child : card->findChildren<QObject *>()) {
        if (child->property("text").toString() == fullContent) complete = true;
    }
    check(complete, "4 KiB content remains complete in compact preview");
    check(card->property("name").toString() == fullName + ".txt", "64-byte name remains complete");
    check(bar->height() < 600, "maximum content does not expand to a full-screen panel");
    broker->setProperty("state", "submitting"); QTest::qWait(30);
    check(!bar->isVisible(), "password handover hides bar");
    QMetaObject::invokeMethod(bar, "showBar"); QTest::qWait(30);
    check(!bar->isVisible(), "activation cannot cover password dialog");
    broker->setProperty("state", "verified"); QTest::qWait(80);
    check(bar->isVisible(), "outcome returns to bar");
    check(input->property("text").toString().isEmpty(), "successful execution clears the command");
    QMetaObject::invokeMethod(bar, "dismiss"); QTest::qWait(20);
    check(!bar->isVisible(), "outside-click endpoint dismisses bar");
    QMetaObject::invokeMethod(bar, "showBar"); QTest::qWait(50);
    bar->close(); QTest::qWait(20);
    check(!bar->isVisible(), "close dismisses without destroying instance");
    QMetaObject::invokeMethod(bar, "showBar"); QTest::qWait(50);
    check(bar->isVisible(), "same instance reopens after close");
    check(broker->property("requests").toInt() == 0, "lifecycle never submits a task");
    std::puts("PASS: blur, dismiss, reopen, approval handover, no implicit task");
    return 0;
}
