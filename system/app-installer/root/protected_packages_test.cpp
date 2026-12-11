#include "protected_packages.h"
#include <QCoreApplication>
#include <iostream>
int main(int argc,char **argv) {
    QCoreApplication app(argc,argv);
    const QByteArray valid="networkmanager\npolkit\nmesa\npipewire\ngdm\nlinux-firmware\nlinux\nexample-base\n";
    const auto names=parseProtectedPackages(valid);
    for(const auto &name:names) {
        try {refuseProtectedRemoval(name,names);return 1;}
        catch(const std::runtime_error &e) {if(QByteArray(e.what())!="protected_package")return 2;}
    }
    refuseProtectedRemoval("optional-desktop-app",names);
    for(const QByteArray &bad:{QByteArray{},QByteArray("mesa\n"),valid+"mesa\n",valid+"bad;id\n"}) {
        try {parseProtectedPackages(bad);return 3;}
        catch(const std::runtime_error &) {}
    }
    std::cout<<"protected base packages refused; invalid policy fails closed\n";
}
