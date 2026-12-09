# Storage defaults

The installed system uses a weekly trim timer. The timer delegates discard support to the kernel and the underlying device. The development image and the physical installer select `noatime` for ext4 root filesystems. The physical installer also sets it for the persistent state partition. On an ext4 consistency error, `errors=remount-ro` asks the kernel to stop accepting writes to the affected filesystem. Recovery then requires inspecting the journal and checking the unmounted filesystem.

The journald drop-in budgets 256 MiB for persistent system journals, reserves 1 GiB of free space, and budgets 64 MiB for runtime journals. Journald applies these limits through journal rotation. A large active journal or another writer can still fill a volume. On the A/B layout, `/var/log` is a bind mount from `/state`. The limits apply to systemd journals only. Application audit files and package, thumbnail, model and browser caches have separate retention requirements.

Settings reads free and total space for the running root and for a separately mounted `/state`. Opening this page has no mount or repair side effects.
