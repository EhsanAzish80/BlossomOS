#include <QApplication>
#include <QCoreApplication>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusVirtualObject>
#include <QPointer>
#include <QQmlApplicationEngine>
#include <QUrl>
#include <QWindow>

// Presentation only: this endpoint can show the existing bar, never submit,
// approve, or execute a request. Session-bus name ownership is atomic.
class Activation final : public QDBusVirtualObject {
public:
    QPointer<QWindow> window;
    QString introspect(const QString &) const override {
        return QStringLiteral("<interface name=\"org.blossomos.AskBlossom\"><method name=\"Activate\"/><method name=\"Dismiss\"/></interface>");
    }
    bool handleMessage(const QDBusMessage &message, const QDBusConnection &bus) override {
        if (message.interface() != QStringLiteral("org.blossomos.AskBlossom") ||
            (message.member() != QStringLiteral("Activate") && message.member() != QStringLiteral("Dismiss")) || !message.arguments().isEmpty())
            return false;
        if (window)
            QMetaObject::invokeMethod(window, message.member() == QStringLiteral("Activate") ? "showBar" : "dismiss");
        bus.send(message.createReply());
        return true;
    }
};

int main(int argc, char *argv[]) {
    QApplication app(argc, argv);
    QCoreApplication::setApplicationName(QStringLiteral("Ask Blossom"));
    app.setDesktopFileName(QStringLiteral("org.blossomos.AskBlossom"));
    app.setQuitOnLastWindowClosed(false);
    auto bus = QDBusConnection::sessionBus();
    if (!bus.isConnected()) return 1;
    // Keep the private window-owner name separate from the desktop/GApplication ID.
    const QString name = QStringLiteral("org.blossomos.AskBlossom.Window");
    const QString path = QStringLiteral("/org/blossomos/AskBlossom");
    if (!bus.registerService(name)) {
        // A second launch activates the owner. It never loads a second QML UI.
        const auto reply = bus.call(QDBusMessage::createMethodCall(name, path, QStringLiteral("org.blossomos.AskBlossom"), QStringLiteral("Activate")), QDBus::Block, 3000);
        return reply.type() == QDBusMessage::ReplyMessage ? 0 : 1;
    }
    Activation activation;
    if (!bus.registerVirtualObject(path, &activation)) return 1;
    QQmlApplicationEngine engine;
    QObject::connect(&engine, &QQmlApplicationEngine::objectCreationFailed,
                     &app, [] { QCoreApplication::exit(1); }, Qt::QueuedConnection);
    engine.load(QUrl(QStringLiteral("file:///usr/share/blossom-os/gnome/GnomeHost.qml")));
    if (engine.rootObjects().isEmpty()) return 1;
    activation.window = qobject_cast<QWindow *>(engine.rootObjects().first());
    return app.exec();
}
