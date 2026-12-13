# Blossom Arch x86_64 test channel

This is an experimental package channel for an existing, updated Arch Linux x86_64 installation. It is not an installer or a stable distribution. Keep a backup and review package transactions. The model package downloads roughly 1.3 GB of model data.

## Trust the dedicated package key

The full signing-key fingerprint is:

```text
6365733C3BB609758B8E91ED3A7A0BE1D00C2528
```

As root, download the public key and check its fingerprint against the value above before trusting it:

```sh
curl --fail --location --output /tmp/blossom-repo.asc \
  https://raw.githubusercontent.com/EhsanAzish80/BlossomOS/main/distribution/repo/blossom-repo.asc
gpg --show-keys --with-fingerprint /tmp/blossom-repo.asc
pacman-key --add /tmp/blossom-repo.asc
pacman-key --lsign-key 6365733C3BB609758B8E91ED3A7A0BE1D00C2528
```

Add to `/etc/pacman.conf`:

```ini
[blossom]
SigLevel = Required DatabaseRequired
Server = https://github.com/EhsanAzish80/BlossomOS/releases/download/repo-x86_64
```

Package and repository-database signatures are both required. Never disable signature checks to work around an installation failure.

## Account and desktop

Create and log in as the account named **blossom**. The app installer and folder tools expect that account; current session services also expect UID 1000. On a fresh installation, create it as the first regular user. If UID 1000 already belongs to another account, use a disposable installation for this test rather than renumbering existing users.

As root:

```sh
pacman -Syu --needed sudo gdm gnome-control-center nautilus gnome-console
useradd -m -G wheel blossom
passwd blossom
id blossom
```

Keep your existing password-required wheel/sudo and polkit configuration. Wheel membership alone does not enable sudo on a stock Arch installation: use `visudo` to review the standard password-required wheel rule if needed. Do not enable passwordless administration.

## Install, update, remove

Install the complete package set as root:

```sh
pacman -Syu blossom-core blossom-shell blossom-gnome-integration \
  blossom-gnome-desktop-defaults blossom-app-installer blossom-model-runtime
systemctl enable gdm
```

Reboot, select GNOME, and log in as **blossom**, not root. The seven allowed folders are Workspace, Documents, Downloads, Desktop, Pictures, Music and Videos under that account's home directory.

Update through a full system upgrade:

```sh
pacman -Syu
```

To remove Blossom, first save work and leave the desktop session. As root, remove the package set together:

```sh
pacman -R blossom-app-installer blossom-model-runtime \
  blossom-gnome-desktop-defaults blossom-gnome-integration blossom-shell blossom-core
```

Remove the `[blossom]` block from `pacman.conf` afterwards. This command leaves your account, documents and separately installed GNOME packages in place. `blossom-qualification` is VM-only and is never published in this channel.

## Maintainer signing setup

The signing key is dedicated to this channel. Generate it yourself with GnuPG; never commit private keys or paste them into chat. Use an isolated environment you control and retain a secure offline backup. A passphrase-free signing key is used here because the CI secret contains the key and signing is non-interactive.

```sh
gpg --batch --passphrase '' --quick-generate-key \
  "Blossom package channel" rsa3072 sign 0
gpg --list-secret-keys --keyid-format long "Blossom package channel"
FPR="FULL_FINGERPRINT_FROM_THE_PREVIOUS_COMMAND"
gpg --armor --export "$FPR" > distribution/repo/blossom-repo.asc
gpg --armor --export-secret-keys "$FPR" | \
  gh secret set BLOSSOM_REPO_GPG_KEY --repo EhsanAzish80/BlossomOS
```

Do not regenerate the existing channel key for routine builds. Key rotation requires updating this fingerprint and informing users. Only the publish job receives the secret and repository-write permission. Builds fetch Cargo dependencies once in the pinned Arch container, then compile offline. Each published recipe derives `0.r<commit-count>.<short-hash>` from full Git history; source-only image archives retain their seed versions. The model is a separate pinned release; its registry SHA256 remains the trust anchor.
