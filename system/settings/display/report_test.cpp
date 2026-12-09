#include "report.h"

#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <cstdio>

int main() {
    const QJsonObject activeMode{{"width",1920},{"height",1080},{"refresh",59.94},{"current",true}};
    const QJsonObject first{{"name","DP-1"},{"description","First display"},{"enabled",true},
                            {"position",QJsonObject{{"x",-1920},{"y",0}}},{"scale",1.25},
                            {"modes",QJsonArray{activeMode}}};
    const QJsonObject second{{"name","HDMI-A-1"},{"enabled",false}};
    const auto run = [](const QJsonArray &heads) { return displayReport(QJsonDocument(heads).toJson()); };
    const auto result = run({first,second});
    const auto heads = result.value("outputs").toList();
    if (result.value("status") != "ready" || heads.size() != 2) return 1;
    const auto one = heads[0].toMap();
    if (one.value("width") != 1920 || one.value("height") != 1080 || one.value("hz") != 59.94 ||
        one.value("x") != -1920 || one.value("scale") != 1.25 || heads[1].toMap().contains("width")) return 2;
    if (run({first,first}).value("status") != "unavailable" || displayReport("{}").value("status") != "unavailable")
        return 3;
    QJsonObject unknown = first;
    unknown.insert("modes",QJsonArray{});
    if (run({unknown}).value("outputs").toList()[0].toMap().contains("width")) return 4;
    unknown.insert("modes",QJsonArray{activeMode,activeMode});
    if (run({unknown}).value("status") != "unavailable") return 5;
    if (run({second}).value("outputs").toList().size() != 1 ||
        run({}).value("status") != "ready" || displayReport(QByteArray(512*1024+1,'x')).value("status") != "unavailable")
        return 6;
    std::puts("Display projection: two outputs, negative position, fractional scale, hot-unplug, no current mode and malformed bounds passed.");
    return 0;
}
