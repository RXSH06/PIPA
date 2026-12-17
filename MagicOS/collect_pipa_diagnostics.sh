#!/usr/bin/env bash
set -euo pipefail

build_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
adb="$build_dir/../../tools/platform-tools/adb"

device=$("$adb" shell getprop ro.product.vendor.device | tr -d '\r')
if [[ "$device" != pipa ]]; then
    printf 'Expected vendor device pipa, got %s\n' "${device:-<empty>}" >&2
    exit 1
fi

capture=$(mktemp -d "$build_dir/diagnostics/live-pipa-$(date +%Y%m%d-%H%M%S)-XXXXXX")
printf 'Saving diagnostics in %s\n' "$capture"
"$adb" logcat -d -b all -v threadtime > "$capture/logcat.txt"
"$adb" shell '
for prop in ro.product.vendor.device ro.build.fingerprint ro.vendor.build.fingerprint \
    ro.build.display.id sys.boot_completed ro.boot.slot_suffix ro.sf.lcd_density \
    ro.sf.real_lcd_density ro.boot.product.vendor.sku init.svc.qccsyshal@1.2-service \
    init.svc.qccsyshal_aidl-service init.svc.wfdservice64 init.svc.wfdvndservice; do
    printf "%s=%s\n" "$prop" "$(getprop "$prop")"
done
getenforce
wm size
wm density
settings get system peak_refresh_rate
settings get system min_refresh_rate
pm path com.android.camera
pm path com.qualcomm.wfd.service
pm path com.qti.qcc
service list
' > "$capture/device.txt"
"$adb" shell dumpsys -t 10 media.camera > "$capture/camera.txt"

awk 'tolower($0) ~ /fatal exception|fatal signal|anr in |cannot link executable|dlopen failed|cannot locate symbol|unsatisfiedlinkerror/' \
    "$capture/logcat.txt" > "$capture/errors.txt"
