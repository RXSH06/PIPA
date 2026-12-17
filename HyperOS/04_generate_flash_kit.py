#!/usr/bin/env python3
"""
Xiaomi Pad 6 (pipa) HyperOS Port Suite
Script 04: Generate Fastboot & Recovery Flashing Kit
"""

import os
import sys
import shutil
import configparser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "config.ini"
WORKING_DIR = BASE_DIR / "working"
OUTPUT_DIR = BASE_DIR / "output"

def log(msg, symbol="*"):
    print(f"[{symbol}] {msg}")

def main():
    print("=" * 66)
    print("  Xiaomi Pad 6 (pipa) HyperOS 3 Port - Flashing Kit Generator")
    print("=" * 66)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Copy core boot and firmware images from working/ to output/
    images_to_stage = ["boot.img", "dtbo.img", "vendor_boot.img", "vbmeta.img", "vbmeta_system.img"]
    for img in images_to_stage:
        src = WORKING_DIR / img
        if not src.is_file():
            src = BASE_DIR / "extracted_base" / img
        dst = OUTPUT_DIR / img
        if src.exists():
            log(f"Staging {img} into output/")
            shutil.copy2(src, dst)
        else:
            log(f"Notice: {img} not present in working/ yet.", symbol="i")

    # Generate Linux/macOS flash_all.sh
    flash_all_sh = OUTPUT_DIR / "flash_all.sh"
    flash_all_sh_content = r"""#!/usr/bin/env bash
# RXSH OS (By Rishi) - full fastboot flash for Xiaomi Pad 6 (pipa)
# Flashes firmware, Magisk-rooted boot, dtbo, vendor_boot, vbmeta and super, then WIPES userdata.
# Usage: ./flash_all.sh        (asks for confirmation)
#        ./flash_all.sh -y     (no confirmation)
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ -f "$SCRIPT_DIR/../tools/platform-tools/fastboot" ]; then
    FASTBOOT="$SCRIPT_DIR/../tools/platform-tools/fastboot"
elif command -v fastboot &>/dev/null; then
    FASTBOOT="fastboot"
else
    echo "ERROR: fastboot binary not found!"
    exit 1
fi

# Kernel: Magisk-rooted boot image, falling back to a plain boot.img
if [ -f boot_magisk_rooted.img ]; then
    BOOT_IMG="boot_magisk_rooted.img"
elif [ -f boot.img ]; then
    BOOT_IMG="boot.img"
else
    echo "ERROR: no boot image found (expected boot_magisk_rooted.img or boot.img)."
    exit 1
fi

# Pre-flight: make sure every required image exists BEFORE anything is flashed,
# so a missing file can never leave the tablet half-flashed.
MISSING=0
for img in "$BOOT_IMG" dtbo.img vendor_boot.img vbmeta.img vbmeta_system.img super.img; do
    if [ ! -f "$img" ]; then echo "ERROR: missing $img"; MISSING=1; fi
done
[ "$MISSING" -eq 0 ] || exit 1

echo "=========================================================="
echo "  Flashing RXSH OS (By Rishi) to Xiaomi Pad 6 ('pipa')"
echo "  Fastboot: $FASTBOOT"
echo "  Boot image: $BOOT_IMG"
echo "=========================================================="

echo "Checking connected device..."
DEVICE_CHECK=$("$FASTBOOT" devices)
if [ -z "$DEVICE_CHECK" ]; then
    echo "ERROR: No fastboot device detected! Connect the tablet in Fastboot mode (Power + Volume Down)."
    exit 1
fi
echo "✓ Device detected: $DEVICE_CHECK"

PRODUCT=$("$FASTBOOT" getvar product 2>&1 | grep "product:" | awk '{print $2}' || true)
echo "Device product: $PRODUCT"
if [ "$PRODUCT" != "pipa" ]; then
    echo "ERROR: this ROM is only for Xiaomi Pad 6 (pipa), but the device reports '$PRODUCT'. Aborting."
    exit 1
fi

if [ "$1" != "-y" ]; then
    echo ""
    echo "WARNING: this will ERASE ALL DATA on the tablet (userdata + metadata)."
    read -r -p "Type YES to continue: " CONFIRM
    [ "$CONFIRM" = "YES" ] || { echo "Aborted. Nothing was flashed."; exit 1; }
fi

flash_ab() {
    "$FASTBOOT" flash "${1}_ab" "$2" || "$FASTBOOT" flash "$1" "$2"
}

echo ""
echo "[1/5] Flashing firmware (_ab)..."
for part in abl aop bluetooth cmnlib cmnlib64 devcfg dsp featenabler hyp imagefv keymaster modem qupfw tz uefisecapp xbl xbl_config; do
    if [ -f "${part}.img" ]; then
        echo "Flashing ${part}..."
        flash_ab "$part" "${part}.img" || true
    fi
done

echo ""
echo "[2/5] Flashing boot, dtbo, vendor_boot, vbmeta..."
flash_ab boot "$BOOT_IMG"
flash_ab dtbo dtbo.img
flash_ab vendor_boot vendor_boot.img
flash_ab vbmeta vbmeta.img
flash_ab vbmeta_system vbmeta_system.img

echo ""
echo "[3/5] Flashing dynamic partitions (super.img)..."
"$FASTBOOT" flash super super.img

echo ""
echo "[4/5] Wiping metadata and userdata..."
"$FASTBOOT" format:ext4 metadata || "$FASTBOOT" erase metadata || true
"$FASTBOOT" format:f2fs userdata || "$FASTBOOT" erase userdata || true

echo ""
echo "[5/5] Setting active slot to 'a'..."
"$FASTBOOT" set_active a

echo ""
echo "=========================================================="
echo " Flashing complete! Rebooting tablet into RXSH OS..."
echo "=========================================================="
"$FASTBOOT" reboot
"""
    flash_all_sh.write_text(flash_all_sh_content)
    flash_all_sh.chmod(0o755)
    log(f"Generated Linux/macOS flash script: {flash_all_sh}", symbol="✓")

    # Generate Windows flash_all.bat
    flash_all_bat = OUTPUT_DIR / "flash_all.bat"
    flash_all_bat_content = r"""@echo off
setlocal enabledelayedexpansion
rem RXSH OS (By Rishi) - full fastboot flash for Xiaomi Pad 6 (pipa)
rem Flashes firmware, Magisk-rooted boot, dtbo, vendor_boot, vbmeta and super, then WIPES userdata.
cd /d "%~dp0"

set "FASTBOOT=fastboot"
if exist "%~dp0..\tools\platform-tools\fastboot.exe" set "FASTBOOT=%~dp0..\tools\platform-tools\fastboot.exe"

set "BOOT_IMG="
if exist boot_magisk_rooted.img (set "BOOT_IMG=boot_magisk_rooted.img") else if exist boot.img (set "BOOT_IMG=boot.img")
if "%BOOT_IMG%"=="" (
    echo ERROR: no boot image found ^(expected boot_magisk_rooted.img or boot.img^).
    pause
    exit /b 1
)

rem Pre-flight: every required image must exist before anything is flashed
set "MISSING=0"
for %%I in (%BOOT_IMG% dtbo.img vendor_boot.img vbmeta.img vbmeta_system.img super.img) do (
    if not exist %%I (
        echo ERROR: missing %%I
        set "MISSING=1"
    )
)
if "%MISSING%"=="1" (
    pause
    exit /b 1
)

echo ==========================================================
echo   Flashing RXSH OS (By Rishi) to Xiaomi Pad 6 (pipa)
echo   Boot image: %BOOT_IMG%
echo ==========================================================

"%FASTBOOT%" wait-for-device

set "PRODUCT="
for /f "tokens=2" %%P in ('call "%FASTBOOT%" getvar product 2^>^&1 ^| findstr /b "product:"') do set "PRODUCT=%%P"
echo Device product: %PRODUCT%
if /i not "%PRODUCT%"=="pipa" (
    echo ERROR: this ROM is only for Xiaomi Pad 6 ^(pipa^). Aborting.
    pause
    exit /b 1
)

echo.
echo WARNING: this will ERASE ALL DATA on the tablet (userdata + metadata).
set /p "CONFIRM=Type YES to continue: "
if not "%CONFIRM%"=="YES" (
    echo Aborted. Nothing was flashed.
    pause
    exit /b 1
)

echo.
echo [1/5] Flashing firmware...
for %%P in (abl aop bluetooth cmnlib cmnlib64 devcfg dsp featenabler hyp imagefv keymaster modem qupfw tz uefisecapp xbl xbl_config) do (
    if exist %%P.img (
        echo Flashing %%P...
        "%FASTBOOT%" flash %%P_ab %%P.img || "%FASTBOOT%" flash %%P %%P.img
    )
)

echo.
echo [2/5] Flashing boot, dtbo, vendor_boot, vbmeta...
call :flash_ab boot %BOOT_IMG% || goto :failed
call :flash_ab dtbo dtbo.img || goto :failed
call :flash_ab vendor_boot vendor_boot.img || goto :failed
call :flash_ab vbmeta vbmeta.img || goto :failed
call :flash_ab vbmeta_system vbmeta_system.img || goto :failed

echo.
echo [3/5] Flashing dynamic partitions (super.img)...
"%FASTBOOT%" flash super super.img || goto :failed

echo.
echo [4/5] Wiping metadata and userdata...
"%FASTBOOT%" format:ext4 metadata || "%FASTBOOT%" erase metadata
"%FASTBOOT%" format:f2fs userdata || "%FASTBOOT%" erase userdata

echo.
echo [5/5] Setting active slot to a...
"%FASTBOOT%" set_active a

echo ==========================================================
echo  Flashing complete! Rebooting tablet into RXSH OS...
echo ==========================================================
"%FASTBOOT%" reboot
pause
exit /b 0

:flash_ab
"%FASTBOOT%" flash %1_ab %2 || "%FASTBOOT%" flash %1 %2
exit /b %errorlevel%

:failed
echo.
echo ERROR: a flash step failed. Do NOT reboot; fix the problem and run this script again.
pause
exit /b 1
"""
    flash_all_bat.write_text(flash_all_bat_content, newline="\r\n")
    log(f"Generated Windows flash script: {flash_all_bat}", symbol="✓")

    print("=" * 66)
    log("Flashing kit created successfully inside output/!", symbol="✓")

if __name__ == "__main__":
    main()
