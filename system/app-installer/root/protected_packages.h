#pragma once
#include <QByteArray>
#include <QFile>
#include <QRegularExpression>
#include <QSet>
#include <QString>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <stdexcept>

inline QSet<QString> parseProtectedPackages(const QByteArray &bytes) {
    if (bytes.isEmpty() || bytes.size()>128*1024)
        throw std::runtime_error("protected_packages_unavailable");
    QSet<QString> names;
    const QRegularExpression pattern(QStringLiteral("^[a-z0-9][a-z0-9@+_.-]{0,127}$"));
    for (const auto &line:bytes.split('\n')) {
        if (line.isEmpty())continue;
        const auto name=QString::fromLatin1(line);
        if (!pattern.match(name).hasMatch() || names.contains(name))
            throw std::runtime_error("protected_packages_unavailable");
        names.insert(name);
    }
    const QSet<QString> required{"networkmanager","polkit","mesa","pipewire","gdm","linux-firmware"};
    if (names.size()>8192 || ((names & required)!=required) ||
        !(names.contains("linux") || names.contains("linux-lts") || names.contains("linux-aarch64")))
        throw std::runtime_error("protected_packages_unavailable");
    return names;
}

inline QByteArray readProtectedPackages() {
    const int fd=open("/usr/share/blossom-os/protected-packages",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if(fd<0)throw std::runtime_error("protected_packages_unavailable");
    struct stat before{};
    if(fstat(fd,&before)<0 || !S_ISREG(before.st_mode) || before.st_uid!=0 ||
       (before.st_mode & 0777)!=0644 || before.st_nlink!=1 || before.st_size<=0 ||
       before.st_size>128*1024) {
        close(fd);throw std::runtime_error("protected_packages_unavailable");
    }
    QFile file;
    if(!file.open(fd,QIODevice::ReadOnly,QFileDevice::AutoCloseHandle)) {
        close(fd);throw std::runtime_error("protected_packages_unavailable");
    }
    const auto bytes=file.read(128*1024+1);
    struct stat after{};
    if(file.error()!=QFileDevice::NoError || fstat(file.handle(),&after)<0 ||
       bytes.size()!=before.st_size || before.st_dev!=after.st_dev ||
       before.st_ino!=after.st_ino || before.st_size!=after.st_size ||
       before.st_mtime!=after.st_mtime || before.st_ctime!=after.st_ctime)
        throw std::runtime_error("protected_packages_unavailable");
    parseProtectedPackages(bytes);
    return bytes;
}
inline void refuseProtectedRemoval(const QString &name,const QSet<QString> &base) {
    if(base.contains(name))throw std::runtime_error("protected_package");
}
