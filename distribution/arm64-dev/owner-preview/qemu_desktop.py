"""QEMU hardware for a local Blossom owner desktop on an Apple-silicon Mac."""


def desktop_command(options):
    if list(options) not in ([], ["--network"]):
        raise ValueError("Choose Open Blossom or Open Blossom with Internet.")
    network = "user,model=virtio-net-pci" if options else "none"
    return [
        "qemu-system-aarch64", "-name", "Blossom OS · Local desktop",
        "-machine", "virt,accel=hvf,highmem=on", "-cpu", "host", "-smp", "4", "-m", "6144",
        "-drive", "if=pflash,format=raw,readonly=on,file=/opt/homebrew/share/qemu/edk2-aarch64-code.fd",
        "-drive", "if=none,format=qcow2,file=daily.qcow2,id=disk",
        "-device", "virtio-blk-pci,drive=disk",
        "-device", "virtio-gpu-pci,edid=on,xres=1280,yres=800",
        "-device", "virtio-keyboard-pci", "-device", "virtio-tablet-pci",
        "-device", "virtio-rng-pci", "-nic", network,
        # The pinned ARM64 kernel includes snd_hda_intel and omits snd_virtio.
        "-audiodev", "coreaudio,id=audio0", "-device", "ich9-intel-hda",
        "-device", "hda-output,audiodev=audio0",
        "-serial", "none", "-monitor", "none", "-display", "cocoa,gl=off,zoom-to-fit=off",
    ]
