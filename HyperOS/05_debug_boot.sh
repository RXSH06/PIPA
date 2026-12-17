#!/usr/bin/env bash
# Real-time Bootloop & HAL Crash Debugger for Xiaomi Pad 6 (pipa) HyperOS Port

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Resolve adb
if command -v adb &>/dev/null; then
    ADB="adb"
elif [ -f "$SCRIPT_DIR/tools/platform-tools/adb" ]; then
    ADB="$SCRIPT_DIR/tools/platform-tools/adb"
else
    echo "ERROR: 'adb' binary not found."
    exit 1
fi

echo "=========================================================="
echo "  Xiaomi Pad 6 (pipa) - HyperOS 3 Port Boot Debugger      "
echo "  ADB binary: $ADB                                        "
echo "=========================================================="
echo "Waiting for device to boot..."
echo "If tablet is booting, logs will begin streaming immediately."
echo "Press Ctrl+C to stop logging."
echo ""

$ADB wait-for-device

LOG_FILE="boot_debug_$(date +%Y%m%d_%H%M%S).log"
echo "Logging output to: $LOG_FILE"

# Capture kernel log if available
$ADB shell dmesg > "dmesg_$(date +%Y%m%d_%H%M%S).log" 2>/dev/null || true

# Stream logcat with colorized warning / error highlights
$ADB logcat -b all -v time | tee "$LOG_FILE" | grep --line-buffered -E \
  "AndroidRuntime|FATAL|DEBUG|SurfaceFlinger|zygote|SystemServer|avc: denied|signal [0-9]+|CrashDump"
