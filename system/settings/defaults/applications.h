#pragma once

#include <QObject>
#include <QString>
#include <QVariantList>

class DefaultApplications final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList entries READ entries NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)

public:
    explicit DefaultApplications(QObject *parent = nullptr);
    QVariantList entries() const { return m_entries; }
    QString message() const { return m_message; }

    Q_INVOKABLE void refresh();
    Q_INVOKABLE void useBlossomDefault(const QString &role);

signals:
    void changed();

private:
    void update(const QString &message);
    QVariantList m_entries;
    QString m_message;
};
