#include <QApplication>
#include <QQmlApplicationEngine>
#include <QQmlComponent>
#include <QQuickWindow>
#include <QTest>
#include <cstdio>

static QObject *broker = nullptr;
int main(int argc, char **argv) {
    QApplication app(argc, argv);
    app.setQuitOnLastWindowClosed(false);
    if (argc != 2) return 2;
    qmlRegisterSingletonType<QObject>("Test.Blossom", 1, 0, "BlossomBroker",
        [](QQmlEngine *engine, QJSEngine *) -> QObject * {
            QQmlComponent stub(engine);
            stub.setData("import QtQml\nQtObject { property string state: \"idle\"; property string failureReason: \"\"; property int requests: 0; function requestAgentTurn(text) { requests++ } }", QUrl());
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
    broker->setProperty("state", "waiting"); QTest::qWait(30);
    check(!bar->isVisible(), "approval hides bar");
    QMetaObject::invokeMethod(bar, "showBar"); QTest::qWait(30);
    check(!bar->isVisible(), "activation cannot cover pending approval");
    broker->setProperty("state", "verified"); QTest::qWait(80);
    check(bar->isVisible(), "outcome returns to bar");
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
