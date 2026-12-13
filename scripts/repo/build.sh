#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
cd "$repo"
[[ $(git rev-parse --is-shallow-repository) == false ]] || { echo 'Full Git history required'; exit 1; }
export BLOSSOM_REPO_ROOT="$repo"
export PKGDEST="$repo/channel/packages"
mkdir -p "$PKGDEST" "$repo/channel/inputs"
# Publish the reviewed recipes only, without implicit split debug packages.
cp /etc/makepkg.conf "$repo/channel/makepkg.conf"
cat >> "$repo/channel/makepkg.conf" <<'CONF'
OPTIONS=("${OPTIONS[@]/#debug/!debug}")
CONF
python3 scripts/repo/download_inputs.py "$repo/channel/inputs"
# One networked Cargo preparation step, inside the same pinned container.
cargo fetch --locked
export CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS=2
export BLOSSOM_LLAMA_MODEL="$repo/channel/inputs/Qwen3-1.7B-Q4_K_M.gguf"
export BLOSSOM_LLAMA_MODEL_LICENSE="$repo/channel/inputs/Qwen.LICENSE"
export BLOSSOM_LLAMA_RUNTIME_ARCHIVE="$repo/channel/inputs/llama-b10775-bin-ubuntu-x64.tar.gz"
export BLOSSOM_MODEL_GATEWAY="$repo/distribution/packages/blossom-core/src/target/release/blossom-model-gateway"
mapfile -t packages < <(python3 -c 'from scripts.repo.check_artifacts import PUBLISHED; print("\n".join(PUBLISHED))')
for recipe in distribution/packages/blossom-*/PKGBUILD; do
  name=$(basename "$(dirname "$recipe")")
  [[ $name == blossom-qualification ]] && continue
  [[ " ${packages[*]} " == *" $name "* ]] || { echo "Unclassified published recipe: $name"; exit 1; }
done
for name in "${packages[@]}"; do
  makepkg --config "$repo/channel/makepkg.conf" --nodeps --noconfirm --dir "$repo/distribution/packages/$name"
done
python3 scripts/repo/check_artifacts.py "$PKGDEST"
