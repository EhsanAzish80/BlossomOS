#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
cd "$repo"
out="$repo/channel/packages"
source_revision=$(git -c safe.directory="$repo" rev-parse HEAD)
python3 scripts/repo/check_artifacts.py "$out"
export GNUPGHOME
GNUPGHOME=$(mktemp -d "${RUNNER_TEMP:-/tmp}/blossom-sign.XXXXXX")
chmod 700 "$GNUPGHOME"
trap 'gpgconf --kill all || true; rm -rf "$GNUPGHOME"' EXIT
expected=$(gpg --batch --with-colons --show-keys distribution/repo/blossom-repo.asc | awk -F: '$1=="fpr" {print $10; exit}')
[[ $expected =~ ^[A-F0-9]{40}$ ]] || { echo 'Invalid public key fingerprint'; exit 1; }
printf '%s' "$BLOSSOM_REPO_GPG_KEY" | gpg --batch --import
unset BLOSSOM_REPO_GPG_KEY
mapfile -t keys < <(gpg --batch --with-colons --list-secret-keys | awk -F: '$1=="sec" {primary=1; next} primary && $1=="fpr" {print $10; primary=0}')
[[ ${#keys[@]} == 1 && ${keys[0]} == "$expected" ]] || { echo 'Signing secret does not match the committed public key'; exit 1; }
for package in "$out"/*.pkg.tar.zst; do
  gpg --batch --yes --pinentry-mode loopback --passphrase '' --local-user "$expected" --detach-sign "$package"
done
repo-add --sign --key "$expected" "$out/blossom.db.tar.gz" "$out"/*.pkg.tar.zst
cp distribution/repo/blossom-repo.asc "$out/"
printf '%s\n' "$source_revision" > "$out/SOURCE_REVISION"
# Refuse an already contaminated release as well as local qualification archives.
check_release() {
  local names
  names=$(gh api "repos/$GITHUB_REPOSITORY/releases/tags/repo-x86_64" --jq '.assets[].name')
  if printf '%s\n' "$names" | grep -Eq '^blossom-qualification.*\.pkg\.tar\.zst'; then
    echo 'Qualification archive present in release'; return 1
  fi
}
if gh release view repo-x86_64 --repo "$GITHUB_REPOSITORY" >/dev/null 2>&1; then
  check_release
else
  gh release create repo-x86_64 --repo "$GITHUB_REPOSITORY" --target "$source_revision" \
    --prerelease --latest=false --title 'Blossom Arch x86_64 test channel' --notes 'Rolling signed package test channel.'
fi
# Upload package payloads first; expose the new signed index only afterwards.
gh release upload repo-x86_64 --repo "$GITHUB_REPOSITORY" --clobber \
  "$out"/*.pkg.tar.zst "$out"/*.pkg.tar.zst.sig "$out/blossom-repo.asc" "$out/SOURCE_REVISION"
gh release upload repo-x86_64 --repo "$GITHUB_REPOSITORY" --clobber \
  "$out"/blossom.db* "$out"/blossom.files*
check_release
