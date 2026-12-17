#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=================================================================="
echo "  Xiaomi Pad 6 (pipa) - HyperOS 3 Port Environment Setup          "
echo "=================================================================="

# 1. Create directory structure
echo "[1/4] Initializing port workspace directory layout..."
mkdir -p "$SCRIPT_DIR/input_base"
mkdir -p "$SCRIPT_DIR/input_port"
mkdir -p "$SCRIPT_DIR/extracted_base"
mkdir -p "$SCRIPT_DIR/extracted_port"
mkdir -p "$SCRIPT_DIR/working"
mkdir -p "$SCRIPT_DIR/output"
mkdir -p "$SCRIPT_DIR/tools"

echo "✓ Directories initialized:"
echo "   - input_base/     -> Place official pipa stock fastboot/recovery ZIP here"
echo "   - input_port/     -> Place donor HyperOS 3 tablet ZIP here"
echo "   - extracted_base/ -> Unpacked base partitions"
echo "   - extracted_port/ -> Unpacked donor partitions"
echo "   - working/        -> Staged and patched files"
echo "   - output/         -> Final flashable images & fastboot kit"

# 2. Check Python version & dependencies
echo ""
echo "[2/4] Checking Python environment..."
python3 -c "import sys; print(f'Python version: {sys.version}')"
python3 -m pip --version || {
    echo "ERROR: pip is required. Please install python3-pip."
    exit 1
}

# 3. Check for external tooling
echo ""
echo "[3/4] Checking required command-line binaries..."

MISSING_TOOLS=()
for cmd in 7z python3; do
    if ! command -v "$cmd" &>/dev/null; then
        MISSING_TOOLS+=("$cmd")
    fi
done

if [ ${#MISSING_TOOLS[@]} -gt 0 ]; then
    echo "Missing required system packages: ${MISSING_TOOLS[*]}"
    echo "Install with: sudo apt-get update && sudo apt-get install -y p7zip-full python3-pip"
else
    echo "✓ Essential host utilities are present."
fi

# Optional Android & Image tools verification
echo ""
echo "[4/4] Checking partition & image manipulation binaries..."
for img_tool in fsck.erofs mkfs.erofs lpmake simg2img img2simg; do
    if command -v "$img_tool" &>/dev/null; then
        echo "✓ Found: $img_tool at $(command -v "$img_tool")"
    else
        echo "ℹ Note: '$img_tool' not found in PATH. Recommended package: erofs-utils android-sdk-libsparse-utils"
    fi
done

echo ""
echo "=================================================================="
echo " Environment verified!"
echo " Next steps:"
echo " 1. Copy your pipa stock ROM (ZIP or payload.bin) into: input_base/"
echo " 2. Copy your HyperOS 3 donor ROM (ZIP or payload.bin) into: input_port/"
echo " 3. Run: python3 01_extract_roms.py"
echo "=================================================================="
