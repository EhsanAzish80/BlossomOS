#include "report.h"

#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QSet>
#include <cmath>
#include <limits>

namespace {
constexpr int MaxHeads = 32;
constexpr int MaxModesPerHead = 512;

bool integer(const QJsonValue &value, int minimum, int maximum) {
    if (!value.isDouble()) return false;
    const double n = value.toDouble();
    return n >= minimum && n <= maximum && std::floor(n) == n;
}

QString displayString(const QJsonValue &value, int maximum) {
    if (!value.isString()) return {};
    const auto text = value.toString();
    if (text.toUtf8().size() > maximum) return {};
    for (auto scalar : text.toStdU32String()) if (!QChar::isPrint(scalar)) return {};
    return text;
}
}

QVariantMap displayReport(const QByteArray &bytes) {
    const QVariantMap unavailable{{QStringLiteral("status"), QStringLiteral("unavailable")}};
    if (bytes.isEmpty() || bytes.size() > 512 * 1024) return unavailable;
    const auto doc = QJsonDocument::fromJson(bytes);
    if (!doc.isArray() || doc.array().size() > MaxHeads) return unavailable;
    QSet<QString> connectors;
    QVariantList outputs;
    for (const auto headValue : doc.array()) {
        const auto head = headValue.toObject();
        const auto connector = displayString(head.value("name"), 128);
        if (connector.isEmpty() || connectors.contains(connector) || !head.value("enabled").isBool())
            return unavailable;
        connectors.insert(connector);
        const auto description = displayString(head.value("description"), 512);
        QVariantMap output{{"name",connector}, {"description",description},
                           {"enabled",head.value("enabled").toBool()}};
        if (head.value("enabled").toBool()) {
            auto scale = head.value("scale").toDouble();
            if (!std::isfinite(scale) || scale <= 0 || scale > 16) return unavailable;
            output.insert("scale",scale);
            const auto position = head.value("position").toObject();
            for (const auto &coordinate : {QStringLiteral("x"), QStringLiteral("y")}) {
                if (!integer(position.value(coordinate),std::numeric_limits<int>::min(),std::numeric_limits<int>::max()))
                    return unavailable;
                output.insert(coordinate,position.value(coordinate).toInt());
            }
            const auto modes = head.value("modes");
            if (!modes.isArray() || modes.toArray().size() > MaxModesPerHead) return unavailable;
            for (const auto modeValue : modes.toArray()) {
                const auto mode = modeValue.toObject();
                if (!mode.value("current").isBool()) return unavailable;
                if (!mode.value("current").toBool()) continue;
                const auto hz = mode.value("refresh").toDouble(-1);
                if (output.contains("width") || !integer(mode.value("width"),1,65535) ||
                    !integer(mode.value("height"),1,65535) || !std::isfinite(hz) || hz < 0 || hz > 1000)
                    return unavailable;
                output.insert("width",mode.value("width").toInt());
                output.insert("height",mode.value("height").toInt());
                if (hz > 0) output.insert("hz",hz);
            }
        }
        outputs.append(output);
    }
    return {{"status",QStringLiteral("ready")},{"outputs",outputs}};
}
