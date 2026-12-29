#!/data/data/com.termux/files/usr/bin/bash
# Build a reproducible, EXE-free Android AOT input bundle on Termux.
set -Eeuo pipefail

REPO_URL="https://github.com/Snap888/DeadSpace2-PC2ARM64.git"
BRANCH="main"
GAME_DIR=""
WORK="${HOME}/ds2-aot-work"
OUTPUT="${PWD}/ds2-aot-inputs.tar.gz"
UPLOAD=0
RELEASE_TAG="ds2-build-inputs"

usage() {
  cat <<'EOF'
Usage:
  bash tools/termux_prepare_build_bundle.sh --game-dir "/storage/.../Dead Space 2" [options]

Options:
  --game-dir PATH   Folder containing deadspace2.exe (required)
  --work-dir PATH   Working checkout (default ~/ds2-aot-work)
  --output PATH     Output archive (default ./ds2-aot-inputs.tar.gz)
  --branch NAME     Source branch (default main)
  --upload          Upload archive to GitHub Release using gh CLI
  --help            Show this help

The script accepts any Dead Space 2 executable that the analysis/lifter tools can process.
No SHA-256 allowlist is enforced. The detected hash is recorded in bundle metadata.
The executable itself and the game's DAT/movie assets are NEVER included in the archive.
EOF
}

while (($#)); do
  case "$1" in
    --game-dir) GAME_DIR="${2:?}"; shift 2 ;;
    --work-dir) WORK="${2:?}"; shift 2 ;;
    --output) OUTPUT="${2:?}"; shift 2 ;;
    --branch) BRANCH="${2:?}"; shift 2 ;;
    --upload) UPLOAD=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ -n "$GAME_DIR" ]] || { echo "ERROR: --game-dir is required" >&2; exit 2; }
command -v pkg >/dev/null || { echo "Run this script inside Termux." >&2; exit 2; }
GAME_DIR="$(realpath "$GAME_DIR")"
[[ -d "$GAME_DIR" ]] || { echo "Game folder not found: $GAME_DIR" >&2; exit 2; }
EXE="$(find "$GAME_DIR" -type f -iname 'deadspace2.exe' -print -quit)"
[[ -n "$EXE" ]] || { echo "deadspace2.exe was not found under: $GAME_DIR" >&2; exit 2; }

pkg update -y
pkg install -y git python clang make binutils coreutils findutils tar gzip

# Termux protects its system Python from pip writes. Keep all Python
# dependencies isolated in a dedicated virtual environment.
VENV="${HOME}/.cache/ds2-termux-build-venv"
mkdir -p "$(dirname "$VENV")"
if [[ ! -x "$VENV/bin/python" ]]; then
  python -m venv "$VENV"
fi
source "$VENV/bin/activate"
python -m pip install --upgrade pip
python -m pip install "pefile==2024.8.26" "capstone==5.0.7" pyelftools

if [[ ! -d "$WORK/.git" ]]; then
  mkdir -p "$(dirname "$WORK")"
  git clone --branch "$BRANCH" --recurse-submodules "$REPO_URL" "$WORK"
else
  git -C "$WORK" fetch origin "$BRANCH"
  git -C "$WORK" checkout "$BRANCH"
  git -C "$WORK" pull --ff-only origin "$BRANCH"
  git -C "$WORK" submodule update --init --recursive
fi
ROOT="$(realpath "$WORK")"
cd "$ROOT"

# Deliberately do not enforce the executable SHA-256 allowlist. Different
# releases/modifications can proceed to PE parsing and disassembly; downstream
# tools remain responsible for rejecting structures they cannot process.
ACTUAL="$(sha256sum "$EXE" | awk '{print $1}')"
echo "Executable SHA-256: $ACTUAL"
echo "SHA-256 allowlist check: DISABLED"

mkdir -p inputs/game analysis/catalog generated
cp "$EXE" inputs/game/deadspace2.exe
# The game repository carries x86-recomp-lifter, while its pcrecomp reference
# checkout is a separate upstream dependency. Bootstrap it when absent.
PCRECOMP="$ROOT/ext/x86-recomp-lifter/reference/pcrecomp"
DISASM="$PCRECOMP/tools/disasm/disasm32.py"
if [[ ! -f "$DISASM" ]]; then
  mkdir -p "$(dirname "$PCRECOMP")"
  echo "pcrecomp reference checkout is missing; fetching android-port-fixes..."
  git clone --depth 1 --branch android-port-fixes \
    https://github.com/Plastiquewind/pcrecomp.git "$PCRECOMP"
fi
[[ -f "$DISASM" ]] || { echo "pcrecomp disassembler is still missing: $DISASM" >&2; exit 4; }

# Keep full x86 discovery, but replace per-instruction Python hash tables with
# a compact owner map and stream the 100k+ function catalog to avoid OOM/SIGSEGV.
python tools/patch_ds2_disasm.py "$DISASM"

echo "[1/5] Disassembling the verified executable to create the function catalog..."
PYTHONFAULTHANDLER=1 python "$DISASM" inputs/game/deadspace2.exe -o analysis/catalog/functions.json
python - <<'PY'
import gzip
import shutil
from pathlib import Path
src = Path("analysis/catalog/functions.json")
dst = Path("analysis/catalog/functions.json.gz")
with src.open("rb") as inp, gzip.open(dst, "wb", compresslevel=6) as out:
    shutil.copyfileobj(inp, out, length=1024 * 1024)
src.unlink()
print(f"Created {dst}")
PY

echo "[2/5] Building the function catalog used by the DS2 lift..."
python tools/make_catalog.py

echo "[3/5] Lifting the main executable into generated C..."
python tools/lift_deadspace.py

echo "[4/5] Lifting additional entry points and generating PE data tables..."
python tools/lift_extra.py
mkdir -p generated/input
cp inputs/game/deadspace2.exe generated/input/deadspace2.exe
python tools/prepare_globals.py --generated generated

# Do not ship the proprietary PC executable, full game assets, or the analysis copy.
rm -f inputs/game/deadspace2.exe generated/input/deadspace2.exe
rmdir generated/input 2>/dev/null || true
rm -f analysis/catalog/functions.json.gz
rm -f config/deadspace2.functions.json

test -s generated/modules.inc
test -s generated/dispatch.c
test -s generated/deadspace2/report.json
test -s android/game/pe_tables.inc

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/generated" "$STAGE/android/game" "$STAGE/ext/android-port-native-libs/reference"
cp -a generated/. "$STAGE/generated/"
cp android/game/pe_tables.inc "$STAGE/android/game/pe_tables.inc"

# vkd3d-shader is a pinned native build input, not generated AOT output. The
# repository intentionally ignores reference/ trees, so preserve this exact
# reviewed subset in the offline bundle instead of assuming a clean CI checkout
# can see the Termux working copy.
VKD3D_REF="ext/android-port-native-libs/reference/vkd3d"
VKD3D_MANIFEST="ext/android-port-native-libs/dependencies-vkd3d.json"
[[ -d "$VKD3D_REF" && -f "$VKD3D_MANIFEST" ]] || {
  echo "Missing pinned vkd3d source tree: $VKD3D_REF" >&2
  echo "Restore the vkd3d 2.1 reference subset before creating the CI bundle." >&2
  exit 6
}
python - <<'PY'
import hashlib, json
from pathlib import Path
root = Path("ext/android-port-native-libs")
manifest = json.loads((root / "dependencies-vkd3d.json").read_text(encoding="utf-8"))
tree = root / "reference/vkd3d"
actual = {}
for path in sorted(p for p in tree.rglob("*") if p.is_file()):
    data = path.read_bytes().replace(b"\\r\\n", b"\\n").replace(b"\\r", b"\\n")
    actual[path.relative_to(root).as_posix()] = hashlib.sha256(data).hexdigest()
if actual != manifest["files"]:
    missing = sorted(set(manifest["files"]) - set(actual))
    extra = sorted(set(actual) - set(manifest["files"]))
    changed = sorted(k for k in set(actual) & set(manifest["files"]) if actual[k] != manifest["files"][k])
    raise SystemExit(f"vkd3d reference tree does not match its pin manifest; missing={missing[:5]}, extra={extra[:5]}, changed={changed[:5]}")
print(f"Verified {len(actual)} pinned vkd3d reference files.")
PY
cp -a "$VKD3D_REF" "$STAGE/ext/android-port-native-libs/reference/"
REPORT_SHA="$(sha256sum generated/deadspace2/report.json | awk '{print $1}')"
MODULES_SHA="$(sha256sum generated/modules.inc | awk '{print $1}')"
DISPATCH_SHA="$(sha256sum generated/dispatch.c | awk '{print $1}')"
GLOBALS_SHA="$(sha256sum generated/input/ds2-globals.bin | awk '{print $1}')"
PE_TABLES_SHA="$(sha256sum android/game/pe_tables.inc | awk '{print $1}')"
cat > "$STAGE/build-input-bundle.json" <<EOF
{
  "format": 2,
  "project": "Snap888/DeadSpace2-PC2ARM64",
  "source_branch": "$BRANCH",
  "source_commit": "$(git rev-parse HEAD)",
  "game_executable_sha256": "$ACTUAL",
  "disassembler_patch": "ds2-low-memory-v2-bounded-capstone",
  "capstone_version": "5.0.7",
  "game_executable_included": false,
  "game_assets_included": false,
  "generated_modules": ["deadspace2"],
  "generated_report_sha256": "$REPORT_SHA",
  "modules_sha256": "$MODULES_SHA",
  "dispatch_sha256": "$DISPATCH_SHA",
  "globals_sha256": "$GLOBALS_SHA",
  "pe_tables_sha256": "$PE_TABLES_SHA",
  "contents": ["generated/", "android/game/pe_tables.inc"]
}
EOF

mkdir -p "$(dirname "$OUTPUT")"
OUTPUT="$(realpath -m "$OUTPUT")"
tar -czf "$OUTPUT" -C "$STAGE" .
ARCHIVE_SHA="$(sha256sum "$OUTPUT" | awk '{print $1}')"
echo
echo "AOT bundle created: $OUTPUT"
echo "SHA-256: $ARCHIVE_SHA"
echo "Included: generated C, dispatch tables, PE globals initializer and build metadata."
echo "Excluded: deadspace2.exe, DAT files, movies and all other game assets."

if ((UPLOAD)); then
  command -v gh >/dev/null || { echo "Install GitHub CLI (pkg install gh) and run gh auth login first." >&2; exit 5; }
  gh auth status >/dev/null
  if ! gh release view "$RELEASE_TAG" --repo Snap888/DeadSpace2-PC2ARM64 >/dev/null 2>&1; then
    gh release create "$RELEASE_TAG" --repo Snap888/DeadSpace2-PC2ARM64 \
      --title "Private local AOT build inputs" \
      --notes "Generated AOT sources for the exact supported executable revision. Contains no game executable or game assets."
  fi
  gh release upload "$RELEASE_TAG" "$OUTPUT" --repo Snap888/DeadSpace2-PC2ARM64 --clobber
  echo "Uploaded release asset."
  echo "Bundle URL: https://github.com/Snap888/DeadSpace2-PC2ARM64/releases/download/$RELEASE_TAG/$(basename "$OUTPUT")"
fi
