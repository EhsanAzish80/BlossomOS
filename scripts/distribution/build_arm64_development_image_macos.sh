#!/usr/bin/env bash
set -euo pipefail

repo=$(cd "$(dirname "$0")/../.." && pwd -P)
profile=${BLOSSOM_ARM64_COLIMA_PROFILE:-blossom-arm64}
image_mode=${BLOSSOM_ARM64_IMAGE_MODE:-development}
compositor=gnome
context="colima-$profile"
rootfs_name=ArchLinuxARM-aarch64-latest.tar.gz
rootfs_url=${BLOSSOM_ARM64_ROOTFS_URL:-https://ca.us.mirror.archlinuxarm.org/os/$rootfs_name}
rootfs_sha256=${BLOSSOM_ARM64_ROOTFS_SHA256:-42a4eeaa038994ffd31fa173256ef2f0ef511358eeb41b9ea1f8626391b9b319}

case "$image_mode" in
  development) ;;
  *) echo "error: BLOSSOM_ARM64_IMAGE_MODE must be development; run qualification in a disposable overlay" >&2; exit 2 ;;
esac
output=${1:-"$repo/.local-arm64-gnome"}
[[ ${BLOSSOM_ARM64_COMPOSITOR:-gnome} == gnome ]] || { echo "error: only the GNOME image profile is supported" >&2; exit 2; }

if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
  echo "error: this builder requires an Apple-silicon Mac" >&2
  exit 2
fi
for command in colima curl docker git python3 qemu-img shasum; do
  command -v "$command" >/dev/null || { echo "error: missing command: $command" >&2; exit 2; }
done

if [[ -n $(git -C "$repo" status --porcelain --untracked-files=no) ]]; then
  echo "error: tracked source changes must be committed before image assembly" >&2
  exit 2
fi
source_commit=$(git -C "$repo" rev-parse HEAD)

registry_value() {
  python3 -c 'import json,sys; value=json.load(open(sys.argv[1]));
for key in sys.argv[2:]: value=value[key]
print(value)' "$@"
}

fetch_exact() {
  local url=$1 expected=$2 destination=$3 actual
  if [[ ! -f $destination ]]; then
    curl -fL --retry 3 "$url" -o "$destination.part"
    mv "$destination.part" "$destination"
  fi
  actual=$(shasum -a 256 "$destination" | awk '{print $1}')
  if [[ $actual != "$expected" ]]; then
    echo "error: pinned input digest mismatch for $destination" >&2
    exit 1
  fi
}

mkdir -p "$output"
output=$(cd "$output" && pwd -P)
case "$output" in
  "$repo"/*|/Volumes/Lacie/AI-Scratch/codex/*) ;;
  *) echo "error: choose a task directory in the checkout or on LaCie scratch" >&2; exit 2 ;;
esac
raw="$output/image/blossom-os-arm64-development.raw"
qcow="$output/image/blossom-os-arm64-development.qcow2"
image_work="$output/work/arm64-image"
# Never traverse a linked output directory when creating or cleaning a candidate.
for dir in image work diagnostics; do
  if [[ -L $output/$dir ]]; then
    echo "error: refusing linked build output: $output/$dir" >&2
    exit 1
  fi
done
lock="$output/.blossom-build-in-progress"
if ! mkdir "$lock"; then
  echo "error: another build or an interrupted build owns this directory: $output" >&2
  exit 1
fi
# Do not run cleanup on paths until ownership of every candidate path is established.
for path in "$raw" "$qcow" "$output/image/SHA256SUMS" "$image_work"; do
  if [[ -e $path || -L $path ]]; then
    rmdir "$lock"
    echo "error: preserving existing build output; select a fresh task directory: $path" >&2
    exit 1
  fi
done
build_complete=false
cleanup_build() {
  local status=$?
  trap - EXIT INT TERM
  rm -rf "$image_work"
  if [[ $build_complete != true ]]; then
    rm -f "$raw" "$qcow" "$output/image/SHA256SUMS"
  fi
  rmdir "$lock"
  exit "$status"
}
trap cleanup_build EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
mkdir -p "$output/cache" "$output/image" "$output/work" "$output/diagnostics"

# The populated root, compressed candidate, and builder VM can grow simultaneously.
minimum_free_gib=${BLOSSOM_ARM64_MIN_FREE_GIB:-20}
[[ $minimum_free_gib =~ ^[1-9][0-9]*$ ]] || {
  echo "error: BLOSSOM_ARM64_MIN_FREE_GIB must be a positive integer" >&2
  exit 2
}
available_kib=$(df -Pk "$output" | awk 'NR == 2 {print $4}')
required_kib=$((minimum_free_gib * 1024 * 1024))
if (( available_kib < required_kib )); then
  echo "error: ARM64 image build requires at least ${minimum_free_gib} GiB free; available: $((available_kib / 1024 / 1024)) GiB" >&2
  exit 1
fi
rootfs="$output/cache/$rootfs_name"
fetch_exact "$rootfs_url" "$rootfs_sha256" "$rootfs"

runtime_record="$repo/system/model-runtime/registry/llama-cpp-b10775-aarch64.runtime.json"
model_record="$repo/system/model-runtime/registry/qwen3-4b-instruct-2507-q4_k_m.model.json"
runtime_archive="$output/cache/$(registry_value "$runtime_record" archive)"
model_file="${BLOSSOM_LLAMA_MODEL:-$output/cache/$(registry_value "$model_record" file)}"
model_license="$output/cache/qwen3-4b-instruct-2507.LICENSE"
fetch_exact "$(registry_value "$runtime_record" url)" \
  "$(registry_value "$runtime_record" sha256)" "$runtime_archive"
# This artifact is built from official safetensors, never fetched as a third-party GGUF.
if [[ ! -f $model_file ]] || [[ $(shasum -a 256 "$model_file" | awk '{print $1}') != "$(registry_value "$model_record" sha256)" ]]; then
  echo "error: set BLOSSOM_LLAMA_MODEL to the self-built GGUF matching $model_record; reproduce its recorded build commands" >&2
  exit 1
fi
fetch_exact "$(registry_value "$model_record" license url)" \
  "$(registry_value "$model_record" license sha256)" "$model_license"

if ! colima status "$profile" >/dev/null 2>&1; then
  colima start "$profile" --arch aarch64 --vm-type vz --runtime docker \
    --cpus 6 --memory 10 --disk 30 --kubernetes=false
fi
server_arch=$(docker --context "$context" info --format '{{.Architecture}}')
if [[ "$server_arch" != aarch64 && "$server_arch" != arm64 ]]; then
  echo "error: Docker context $context is $server_arch, not aarch64" >&2
  exit 2
fi

docker --context "$context" run --rm --platform linux/arm64 --privileged \
  --dns 1.1.1.1 \
  --env BLOSSOM_IMAGE_COMMIT="$source_commit" \
  --env BLOSSOM_ARM64_IMAGE_MODE="$image_mode" \
  --env BLOSSOM_ARM64_COMPOSITOR="$compositor" \
  --env BLOSSOM_LLAMA_RUNTIME_ARCHIVE="/output/cache/$(basename "$runtime_archive")" \
  --env BLOSSOM_LLAMA_MODEL="/output/cache/$(basename "$model_file")" \
  --env BLOSSOM_LLAMA_MODEL_LICENSE="/output/cache/$(basename "$model_license")" \
  --volume "$repo:/workspace:ro" \
  --volume "$output:/output" \
  --workdir /workspace \
  ubuntu:24.04 bash -euo pipefail -c '
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install -y --no-install-recommends ca-certificates curl dosfstools e2fsprogs gdisk libarchive-tools mount psmisc rsync util-linux
    scripts/distribution/build_arm64_development_image.sh \
      /output/cache/ArchLinuxARM-aarch64-latest.tar.gz \
      /output/image/blossom-os-arm64-development.raw \
      /output/work/arm64-image
  ' 2>&1 | tee "$output/diagnostics/build-arm64.log"

qemu-img convert -f raw -O qcow2 -c "$raw" "$qcow"
qemu-img check "$qcow"
shasum -a 256 "$qcow" >"$output/image/SHA256SUMS"
rm -f "$raw"
build_complete=true
echo "ARM64 development image ready: $qcow"
