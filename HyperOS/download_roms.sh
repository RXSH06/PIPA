#!/usr/bin/env bash
# Automated Firmware Downloader for Xiaomi Pad 6 (pipa) & Xiaomi Pad 6S Pro 12.4 (sheng) HyperOS 3
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_DIR="$SCRIPT_DIR/input_base"
PORT_DIR="$SCRIPT_DIR/input_port"

mkdir -p "$BASE_DIR" "$PORT_DIR"

# 1. Base ROM: Xiaomi Pad 6 Global Fastboot ROM (pipa - OS2.0.16.0.UMZMIXM)
PIPA_URL="https://bkt-sgp-miui-ota-update-alisgp.oss-ap-southeast-1.aliyuncs.com/OS2.0.16.0.UMZMIXM/pipa_global_images_OS2.0.16.0.UMZMIXM_20260414.0000.00_14.0_global_5f1e2b108a.tgz"
PIPA_FILE="$BASE_DIR/pipa_global_images_OS2.0.16.0.UMZMIXM.tgz"

# 2. Donor ROM: Xiaomi Pad 6S Pro 12.4 China HyperOS 3 Fastboot ROM (sheng - OS3.0.306.0.WNXCNXM)
SHENG_URL="https://bkt-sgp-miui-ota-update-alisgp.oss-ap-southeast-1.aliyuncs.com/OS3.0.306.0.WNXCNXM/sheng_images_OS3.0.306.0.WNXCNXM_20260911.0000.00_16.0_cn_1e29f3b855.tgz"
SHENG_FALLBACK="https://bigota.d.miui.com/OS3.0.306.0.WNXCNXM/sheng_images_OS3.0.306.0.WNXCNXM_20260911.0000.00_16.0_cn_1e29f3b855.tgz"
SHENG_FILE="$PORT_DIR/sheng_images_OS3.0.306.0.WNXCNXM.tgz"

echo "=================================================================="
echo "  Xiaomi Pad 6 (pipa) <- Xiaomi Pad 6S Pro 12.4 (sheng) Downloader"
echo "=================================================================="

download_file() {
    local url="$1"
    local dest="$2"
    local label="$3"
    local fallback="$4"

    echo ""
    echo ">>> Starting Download: $label"
    echo "    Target: $dest"
    echo "    URL:    $url"

    if [ -f "$dest" ]; then
        echo "    File already exists. Checking / resuming if incomplete..."
    fi

    if ! wget -c \
         --tries=20 \
         --waitretry=5 \
         --read-timeout=30 \
         --progress=bar:force \
         -O "$dest" \
         "$url"; then
        if [ -n "$fallback" ]; then
            echo "Primary URL failed. Trying fallback mirror..."
            wget -c \
                 --tries=20 \
                 --waitretry=5 \
                 --read-timeout=30 \
                 --progress=bar:force \
                 -O "$dest" \
                 "$fallback"
        fi
    fi

    echo "✓ Finished download for $label"
}

# Base check
if [ ! -f "$PIPA_FILE" ]; then
    download_file "$PIPA_URL" "$PIPA_FILE" "Xiaomi Pad 6 Base Fastboot ROM (pipa)" ""
else
    echo "✓ Base ROM already present at $PIPA_FILE"
fi

# Donor download
download_file "$SHENG_URL" "$SHENG_FILE" "Xiaomi Pad 6S Pro HyperOS 3 Fastboot ROM (sheng)" "$SHENG_FALLBACK"

echo ""
echo "=================================================================="
echo "  Download completed successfully!                                "
echo "=================================================================="
