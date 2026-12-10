#include <QApplication>
#include <QCoreApplication>
#include <QQmlApplicationEngine>
#include <QUrl>

int main(int argc, char *argv[]) {
    QApplication app(argc, argv);
    QCoreApplication::setApplicationName(QStringLiteral("Ask Blossom"));
    app.setDesktopFileName(QStringLiteral("org.blossomos.AskBlossom"));
    QQmlApplicationEngine engine;
    QObject::connect(&engine, &QQmlApplicationEngine::objectCreationFailed,
                     &app, [] { QCoreApplication::exit(1); }, Qt::QueuedConnection);
    engine.load(QUrl(QStringLiteral("file:///usr/share/blossom-os/gnome/GnomeHost.qml")));
    return app.exec();
}
