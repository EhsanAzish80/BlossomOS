#pragma once
#include <QByteArray>
#include <QVariantMap>

// Fixed projection of compositor-reported desktop topology. No method changes an output.
QVariantMap displayReport(const QByteArray &bytes);
