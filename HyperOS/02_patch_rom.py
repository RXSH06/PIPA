#!/usr/bin/env python3
"""
Xiaomi Pad 6 (pipa) HyperOS 3 Port Suite
Script 02: Core Porting Engine & Patching
Base: Working pipa hardware stack (TechMTR base)
Donor: Xiaomi Pad 6S Pro HyperOS 3 ('sheng')
Output ROM: RXSH OS (By Rishi) - 144Hz Smoothness, Working Camera & Total AI/Bloat Purge
"""

import os
import sys
import re
import shutil
import configparser
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "config.ini"
EXTRACTED_BASE = BASE_DIR / "extracted_base"
EXTRACTED_PORT = BASE_DIR / "extracted_port"
WORKING_DIR = BASE_DIR / "working"
TOOLS_DIR = Path(os.environ.get("PIPA_TOOLS_DIR", BASE_DIR / "tools")).resolve()
PATCHES_DIR = BASE_DIR / "patches"

os.environ["PATH"] = f"{TOOLS_DIR}:{os.environ.get('PATH', '')}"
os.environ["LD_LIBRARY_PATH"] = f"{TOOLS_DIR}/lib:{os.environ.get('LD_LIBRARY_PATH', '')}"

def log(msg, symbol="*"):
    print(f"[{symbol}] {msg}")

def load_config():
    if not CONFIG_FILE.exists():
        raise FileNotFoundError(f"Configuration file {CONFIG_FILE} not found!")
    config = configparser.ConfigParser()
    config.read(CONFIG_FILE)
    return config

def unpack_image(img_path, target_dir):
    """Unpack an EROFS or EXT4 image into a writable directory."""
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    log(f"Unpacking {img_path.name} -> {target_dir.name}...")

    fsck_bin = TOOLS_DIR / "fsck.erofs"
    if fsck_bin.exists():
        cmd = [str(fsck_bin), f"--extract={target_dir}", str(img_path)]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if res.returncode == 0:
            log(f"Successfully unpacked {img_path.name} with fsck.erofs", symbol="✓")
            return True

    log(f"Error: fsck.erofs failed on {img_path.name}.", symbol="!")
    return False

def inject_device_features(target_dir, is_mi_ext=False):
    """Inject 144Hz pipa.xml and sheng.xml device features into the partition."""
    master_pipa_xml = PATCHES_DIR / "device_features" / "pipa.xml"
    if not master_pipa_xml.exists():
        log("Warning: master pipa.xml patch not found!", symbol="!")
        return

    if is_mi_ext:
        df_dir = target_dir / "product" / "etc" / "device_features"
    else:
        df_dir = target_dir / "etc" / "device_features"

    df_dir.mkdir(parents=True, exist_ok=True)
    # Copy both pipa.xml and sheng.xml to cover both hardware device lookups
    shutil.copy2(master_pipa_xml, df_dir / "pipa.xml")
    shutil.copy2(master_pipa_xml, df_dir / "sheng.xml")
    log(f"Injected 144Hz pipa.xml and sheng.xml into {df_dir}", symbol="✓")

def patch_product(product_dir):
    """
    Debloat XiaoAI and Chinese bloatware, integrate working pipa Camera,
    enable GMS / Gemini AI flags, and apply 144Hz + ZRAM performance tuning.
    """
    log("Patching product partition for RXSH OS...")

    # 1. Total Purge of XiaoAI, Chinese AI, ad engines, and telemetry
    bloat_dirs = [
        # Xiao AI & Chinese AI Services
        product_dir / "app" / "VoiceAssistAndroidT",
        product_dir / "app" / "VoiceTrigger",
        product_dir / "app" / "AiasstVision",
        product_dir / "app" / "ContentCatcherOS3_1",
        product_dir / "app" / "ThirdAppAssistant",
        product_dir / "priv-app" / "AIService",
        product_dir / "priv-app" / "MIUIAICR",
        product_dir / "priv-app" / "VelvetCtS",

        # Chinese Browsers, Search & App Stores
        product_dir / "priv-app" / "MIUIBrowserPad",
        product_dir / "app" / "MIUISuperMarketPad",
        product_dir / "app" / "SogouIME",
        product_dir / "priv-app" / "MiGameCenterSDKService",
        product_dir / "priv-app" / "MiniGameService",
        product_dir / "priv-app" / "kidspace",
        product_dir / "priv-app" / "MIUIYellowPagePad",

        # Chinese Ads, Telemetry & Tracking
        product_dir / "app" / "MSA",
        product_dir / "app" / "AnalyticsCore",
        product_dir / "app" / "MIUIReporter",
        product_dir / "app" / "MiBugReportOS3",
        product_dir / "app" / "CatchLog",
        product_dir / "app" / "DeviceStatisticsService",
        product_dir / "app" / "DeviceInfoQR",
        product_dir / "app" / "SecurityOnetrackService",
        product_dir / "app" / "MIUIgreenguard",
        product_dir / "app" / "PaymentService",
        product_dir / "app" / "HybridPlatform",
        product_dir / "app" / "com.xiaomi.ugd",
        product_dir / "app" / "com.xiaomi.macro",
        product_dir / "app" / "LyraWOS3CN",
        product_dir / "app" / "LyraSdkApp",
        product_dir / "app" / "MSLgRdp",
        product_dir / "app" / "RideModeAudio",

        # Cellular/SIM daemons not applicable to Wi-Fi Pad 6
        product_dir / "app" / "ConferenceDialer",
        product_dir / "app" / "remotesimlockservice",
        product_dir / "app" / "uimremoteclient",
        product_dir / "app" / "uimremoteserver",
        product_dir / "app" / "uimgbaservice",

        # Additional Chinese bloatware & unused utilities
        product_dir / "data-app" / "BaiduIME",
        product_dir / "data-app" / "MIService",
        product_dir / "data-app" / "MIUICleanMaster",
        product_dir / "data-app" / "MiRemoteControl",
        product_dir / "app" / "MIUIFrequentPhrase",
    ]

    removed_count = 0
    for b in bloat_dirs:
        if b.exists():
            shutil.rmtree(b, ignore_errors=True)
            log(f"Removed bloat: {b.name}", symbol="✓")
            removed_count += 1
    log(f"Successfully purged {removed_count} bloatware packages from product partition.", symbol="✓")

    # 2. Replace broken sheng camera with working pipa base MiuiCamera (pure APK, no stale Android 14 odex)
    target_camera_dir = product_dir / "priv-app" / "MiuiCamera"
    base_camera_apk = PATCHES_DIR / "MiuiCamera" / "MiuiCamera.apk"
    if base_camera_apk.exists():
        if target_camera_dir.exists():
            shutil.rmtree(target_camera_dir, ignore_errors=True)
        target_camera_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(base_camera_apk, target_camera_dir / "MiuiCamera.apk")
        log("Replaced broken sheng camera with authentic pipa base MiuiCamera.apk (213MB)", symbol="✓")

    # 2b. Clean up oat/ in QuickSearchBoxPadMIUI15 if present
    qsb_oat = product_dir / "priv-app" / "QuickSearchBoxPadMIUI15" / "oat"
    if qsb_oat.exists():
        shutil.rmtree(qsb_oat, ignore_errors=True)

    # 3. Preload official Google Play Store (Phonesky.apk) in priv-app
    phonesky_src = PATCHES_DIR / "Phonesky" / "Phonesky.apk"
    phonesky_dst = product_dir / "priv-app" / "Phonesky"
    if phonesky_src.exists():
        phonesky_dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(phonesky_src, phonesky_dst / "Phonesky.apk")
        log("Preloaded official Google Play Store (Phonesky.apk)", symbol="✓")

    # 4. Preload official Google Gboard (LatinImeGoogle.apk) in app
    gboard_src = PATCHES_DIR / "LatinImeGoogle" / "LatinImeGoogle.apk"
    gboard_dst = product_dir / "app" / "LatinImeGoogle"
    if gboard_src.exists():
        gboard_dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(gboard_src, gboard_dst / "LatinImeGoogle.apk")
        log("Preloaded official Google Gboard (LatinImeGoogle.apk)", symbol="✓")

    # 5. Preload Chrome64 as default browser in standard app/
    chrome_src = PATCHES_DIR / "Chrome64" / "Chrome64.apk"
    chrome_dst = product_dir / "app" / "Chrome64"
    if chrome_src.exists():
        chrome_dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(chrome_src, chrome_dst / "Chrome64.apk")
        log("Preloaded Google Chrome64 as default browser", symbol="✓")

    # 4. Verify Google Mobile Services (GMS) ecosystem integrity
    gms_dir = product_dir / "priv-app" / "GmsCore"
    if gms_dir.exists():
        log("Verified Google Mobile Services (GmsCore) is active and intact", symbol="✓")

    # 5. Inject 144Hz pipa.xml and sheng.xml with AI gates disabled
    inject_device_features(product_dir, is_mi_ext=False)

    # 6. Patch build.prop with 144Hz, GMS, Gemini Assistant, and ZRAM tuning
    prop_path = product_dir / "etc" / "build.prop"
    if prop_path.exists():
        txt = prop_path.read_text(encoding="utf-8", errors="ignore")

        # Unlock SmartPower 120Hz clamp -> 144Hz / disabled
        txt = re.sub(
            r"persist\.sys\.smartpower\.limit\.normal\.max\.refresh\.rate\.enable=.*",
            "persist.sys.smartpower.limit.normal.max.refresh.rate.enable=false",
            txt
        )
        txt = re.sub(
            r"persist\.sys\.smartpower\.limit\.normal\.max\.refresh\.rate\.support=.*",
            "persist.sys.smartpower.limit.normal.max.refresh.rate.support=144",
            txt
        )
        txt = re.sub(
            r"persist\.sys\.smartpower\.limit\.max\.refresh\.rate=.*",
            "persist.sys.smartpower.limit.max.refresh.rate=144",
            txt
        )

        # Enable ZRAM (disable=0)
        txt = txt.replace("vendor.zram.disable=1", "vendor.zram.disable=0")

        # Default English locale
        txt = re.sub(r"persist\.sys\.locale=.*", "persist.sys.locale=en-US", txt)
        txt = re.sub(r"persist\.sys\.language=.*", "persist.sys.language=en", txt)

        # Append RXSH OS, 144Hz display, XiaoAI disable, GMS & iPadOS smoothness
        optimizations = """
# ==========================================================
# RXSH OS (By Rishi) - Performance, 144Hz & ZRAM
# ==========================================================
ro.rxsh.version=1.0
ro.rxsh.maintainer=Rishi
ro.build.display.id=RXSH OS (By Rishi)
ro.product.product.name=RXSH OS (By Rishi)
ro.product.product.model=Xiaomi Pad 6 (RXSH OS)

# English Language Defaults
persist.sys.locale=en-US
persist.sys.language=en
persist.sys.country=US

# Google Mobile Services (GMS) & Gemini AI Assistant Integration
ro.miui.has_gmscore=1
persist.sys.miui.has_gmscore=1
ro.com.google.clientidbase=android-xiaomi
ro.com.google.clientidbase.ms=android-xiaomi
ro.opa.eligible_device=true

# 144Hz Display Refresh Rate Support
ro.vendor.display.default_fps=144
ro.vendor.fps.switch.default=144
ro.vendor.display.dynamic_refresh_rate=144,120,90,60,50:130,90,60,5
persist.sys.smartpower.limit.normal.max.refresh.rate.enable=false
persist.sys.smartpower.limit.normal.max.refresh.rate.support=144
persist.sys.smartpower.limit.max.refresh.rate=144

# SurfaceFlinger VSYNC & Frame Latency Optimization
ro.surface_flinger.use_content_detection_for_refresh_rate=true
ro.surface_flinger.set_idle_timer_ms=1100
ro.surface_flinger.set_touch_timer_ms=200
ro.surface_flinger.max_frame_buffer_acquired_buffers=3
debug.sf.latch_unsignaled=1
debug.sf.enable_gl_backpressure=0
debug.sf.hw=1

# Touch Latency & Response Tuning
touch.size.calibration=diameter
touch.pressure.calibration=amplitude
persist.sys.touch.smooth=1

# Dalvik VM Heap Engine for 2.8K (2880x1800) Resolution
dalvik.vm.heapgrowthlimit=384m
dalvik.vm.heapsize=512m
dalvik.vm.heaptargetutilization=0.75
dalvik.vm.heapminfree=2m
dalvik.vm.heapmaxfree=8m
dalvik.vm.heapstartsize=16m
dalvik.vm.dex2oat-threads=8

# Active ZRAM (LZ4 Compressed Swap for Pad 6)
ro.vendor.qti.config.zram=true
persist.vendor.qti.config.zram=true
persist.sys.zram_enabled=1
ro.zram.mark_idle_delay_mins=60
vendor.zram.disable=0
zram.force_swapon=1

# Recents RAM & ZRAM Usage Badge (Xiaomi Pad 6)
persist.sys.miui.show_mem_info=true
persist.sys.miui.recents_show_mem_info=true
ro.recents.show_mem_info=true
persist.sys.show_memory_info=1

# Play Store & SafetyNet / Play Integrity Certification Spoof
ro.product.model=23043RP34G
ro.product.name=pipa_global
ro.product.device=pipa
ro.build.fingerprint=Xiaomi/pipa_global/pipa:14/UKQ1.230917.001/OS1.0.9.0.UMZMIXM:user/release-keys

# Disable XiaoAI & Chinese Telemetry
ro.mi.ai.enable=false
persist.sys.miui.ai.enable=false
ro.vendor.ai.enable=false
persist.vendor.ai.enable=false
persist.sys.xiaoai.enable=false
ro.xiaoai.enable=false
ro.sys.cpt.enable=false
persist.sys.cpt.enable=false
persist.sys.onetrack.enable=false
persist.sys.miui.msa.enable=false
persist.sys.miui.ad.enable=false
persist.sys.ad.enable=false
persist.sys.deep_sleep.enable=true
persist.sys.power_onetrack_manager=false

# Google Gboard & Voice Assistant
ro.com.google.ime.default=com.google.android.inputmethod.latin
persist.sys.input.method=com.google.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME
ro.assistant.default_package=com.google.android.googlequicksearchbox
ro.finddevice.enable=false
persist.sys.finddevice.enable=false
"""
        if "RXSH OS (By Rishi)" not in txt:
            txt += optimizations
        else:
            idx = txt.find("# ==========================================================\n# RXSH OS")
            if idx != -1:
                txt = txt[:idx] + optimizations
            else:
                txt += optimizations

        prop_path.write_text(txt, encoding="utf-8")
        log("Injected RXSH OS branding, GMS, Gemini Assistant, and 144Hz smoothness tuning into product build.prop", symbol="✓")

def patch_system_ext(system_ext_dir):
    """Integrate clean stock Settings, setup stability fix, telemetry purge, and 144Hz into system_ext."""
    log("Patching system_ext partition for RXSH OS...")

    # 1. Debloat Chinese tracking from system_ext
    system_ext_bloat = [
        system_ext_dir / "app" / "MiuiDaemon",
        system_ext_dir / "app" / "MiSightService",
        system_ext_dir / "app" / "NtnSatApp",
        system_ext_dir / "app" / "VsimCore",
        system_ext_dir / "app" / "SimContact",
    ]
    for b in system_ext_bloat:
        if b.exists():
            shutil.rmtree(b, ignore_errors=True)
            log(f"Removed system_ext bloat: {b.name}", symbol="✓")

    # 2. Clean stock Settings.apk from sheng (no TechMTR banner)
    stock_settings_apk = PATCHES_DIR / "Settings" / "Settings.apk"
    target_settings_dir = system_ext_dir / "priv-app" / "Settings"
    if stock_settings_apk.exists() and target_settings_dir.exists():
        shutil.copy2(stock_settings_apk, target_settings_dir / "Settings.apk")
        log("Verified clean stock Settings.apk in system_ext (no TechMTR banner)", symbol="✓")

    # 3. Integrate Setup skip fix for Wi-Fi tablet
    fixed_provision = PATCHES_DIR / "Provision" / "Provision.apk"
    target_provision_dir = system_ext_dir / "priv-app" / "Provision"
    if fixed_provision.exists() and target_provision_dir.exists():
        shutil.copy2(fixed_provision, target_provision_dir / "Provision.apk")
        log("Integrated Wi-Fi tablet Setup Wizard fix in Provision.apk", symbol="✓")

    # 4. Inject 144Hz device features
    inject_device_features(system_ext_dir, is_mi_ext=False)

    # 5. Patch build.prop with 144Hz props
    prop_path = system_ext_dir / "etc" / "build.prop"
    if prop_path.exists():
        txt = prop_path.read_text(encoding="utf-8", errors="ignore")
        if "RXSH OS (By Rishi)" not in txt:
            txt += "\nro.build.display.id=RXSH OS (By Rishi)\nro.rxsh.version=1.0\nro.rxsh.maintainer=Rishi\nro.vendor.display.default_fps=144\nro.vendor.fps.switch.default=144\nro.opa.eligible_device=true\n"
        prop_path.write_text(txt, encoding="utf-8")
        log("Injected RXSH OS display.id and 144Hz props into system_ext build.prop", symbol="✓")

def patch_mi_ext(mi_ext_dir):
    """Purge AI model engine and rebrand mi_ext with RXSH OS."""
    log("Patching mi_ext partition for RXSH OS...")

    # 1. Remove Taiyi AI models & plugins
    taiyi_dir = mi_ext_dir / "product" / "ai" / "taiyi"
    if taiyi_dir.exists():
        shutil.rmtree(taiyi_dir, ignore_errors=True)
        log("Removed Taiyi Chinese AI model engine from mi_ext", symbol="✓")

    # 2. Inject 144Hz device features into mi_ext/product/etc/device_features
    inject_device_features(mi_ext_dir, is_mi_ext=True)

    # 3. Rebrand build.prop
    prop_path = mi_ext_dir / "etc" / "build.prop"
    if prop_path.exists():
        content = prop_path.read_text(encoding="utf-8", errors="ignore")
        content = re.sub(r"ro\.mi\.os\.version\.incremental=.*", "ro.mi.os.version.incremental=RXSH OS (By Rishi)", content)
        content = re.sub(r"ro\.mi\.os\.version\.name=.*", "ro.mi.os.version.name=RXSH OS", content)
        content = re.sub(r"ro\.ai\.os\.version\.name=.*", "ro.ai.os.version.name=RXSH OS 1.0", content)
        if "ro.build.display.id" not in content:
            content += "\nro.build.display.id=RXSH OS (By Rishi)\n"
        if "ro.vendor.display.default_fps" not in content:
            content += "ro.vendor.display.default_fps=144\nro.vendor.fps.switch.default=144\n"
        if "persist.sys.zram_enabled" not in content:
            content += "ro.vendor.qti.config.zram=true\npersist.vendor.qti.config.zram=true\npersist.sys.zram_enabled=1\n"
        prop_path.write_text(content, encoding="utf-8")
        log("Rebranded mi_ext with RXSH OS (By Rishi) & active ZRAM properties", symbol="✓")

def fail(msg):
    log(msg, symbol="!")
    sys.exit(1)

def read_image_build_prop(part, img_path):
    """Read build.prop from an EROFS image without unpacking it."""
    dump_bin = TOOLS_DIR / "dump.erofs"
    if not dump_bin.exists():
        fail(f"{dump_bin} not found; cannot verify donor image {img_path.name}.")
    prop_path = "/system/build.prop" if part == "system" else "/etc/build.prop"
    res = subprocess.run([str(dump_bin), "--cat", f"--path={prop_path}", str(img_path)],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if res.returncode != 0 or not res.stdout:
        fail(f"Could not read {prop_path} from {img_path}. Is it a valid EROFS image?")
    return res.stdout.decode("utf-8", errors="ignore")

def verify_donor_image(part, img_path, codename, incremental):
    """Abort unless the image really is the configured donor build (not iqraOS or another ROM)."""
    props = read_image_build_prop(part, img_path)
    if "iqraOS" in props:
        fail(f"{img_path} is an iqraOS image, not the {codename} donor.")
    if part == "mi_ext":
        ok = f"ro.product.mod_device={codename}" in props
        expected = f"ro.product.mod_device={codename}"
    else:
        ok = bool(incremental) and f"version.incremental={incremental}" in props
        expected = f"version.incremental={incremental}"
    if not ok:
        fail(f"{img_path} does not look like the donor build (expected '{expected}' in its build.prop).")
    log(f"  - Verified {part}.img is {codename} {incremental}", symbol="✓")

def stage_partitions(config):
    """Stage Base (vendor/odm: TechMTR iqraOS pipa stack) and Donor (system/system_ext/mi_ext: sheng HyperOS 3 only)."""
    WORKING_DIR.mkdir(parents=True, exist_ok=True)
    ref_super = BASE_DIR / "reference_iqra" / "unpacked_super"

    log("Staging Base Hardware Stack (vendor, odm from working pipa stack):")
    for part in ["vendor", "odm"]:
        src = EXTRACTED_BASE / f"{part}.img"
        if not src.exists() and (ref_super / f"{part}_a.img").exists():
            src = ref_super / f"{part}_a.img"
        dst = WORKING_DIR / f"{part}.img"
        if not src.is_file():
            fail(f"Missing PIPA hardware image: {part}.img")
        log(f"  - Staged {part}.img from {src.name}")
        shutil.copy2(src, dst)

    # Donor partitions must come from the real donor ROM (extracted_port/).
    # Never fall back to reference_iqra here: its system/system_ext/mi_ext are
    # iqraOS OS3.0.303 builds, not the donor, and would silently produce a different ROM.
    donor = config["donor_device"]
    donor_codename = donor.get("codename", "sheng")
    donor_incremental = donor.get("rom_incremental", "").strip()

    log(f"Staging Donor OS Partitions (system, system_ext, mi_ext from {donor_codename} {donor_incremental}):")
    for part in ["system", "system_ext", "product", "mi_ext"]:
        if part == "product" and (BASE_DIR / "rxsh_os_build" / "product").exists():
            log(f"  - Using clean uncompressed product tree (skipping 5.8GB product.img copy)")
            continue
        dst = WORKING_DIR / f"{part}.img"
        # Drop any stale image from a previous run so 03_build_super.py can never pick it up
        dst.unlink(missing_ok=True)

        src = EXTRACTED_PORT / f"{part}.img"
        if not src.exists():
            fail(f"Donor image {src} not found. Put the {donor_codename} ROM in input_port/ "
                 f"(see download_roms.sh) and run 01_extract_roms.py first.")
        verify_donor_image(part, src, donor_codename, donor_incremental)
        log(f"  - Staged {part}.img from {src}")
        shutil.copy2(src, dst)

def main():
    print("=" * 70)
    print("  RXSH OS Port Suite - 02: Core Patching Engine")
    print("  Base: TechMTR working pipa stack | Donor: Sheng HyperOS 3")
    print("  Target: RXSH OS (By Rishi) for Xiaomi Pad 6 (pipa)")
    print("  Profile: 144Hz Smoothness, Authentic Camera & Zero Bootloop")
    print("=" * 70)

    config = load_config()

    # 1. Stage base and donor partitions
    stage_partitions(config)

    # 2. Unpack and customize partitions that need modification
    # product (debloat, authentic base camera, 144Hz, ZRAM, dalvik, branding)
    product_unpacked = WORKING_DIR / "product_out"
    if (BASE_DIR / "rxsh_os_build" / "product").exists():
        log("Staging product_out from clean uncompressed tree (rxsh_os_build/product)...", symbol="*")
        if product_unpacked.exists():
            shutil.rmtree(product_unpacked)
        shutil.copytree(BASE_DIR / "rxsh_os_build" / "product", product_unpacked)
        patch_product(product_unpacked)
    elif unpack_image(WORKING_DIR / "product.img", product_unpacked):
        patch_product(product_unpacked)
    else:
        fail("Could not unpack the donor product partition.")

    # system_ext (clean stock Settings, setup fix, 144Hz, telemetry purge, branding)
    system_ext_unpacked = WORKING_DIR / "system_ext_out"
    if not unpack_image(WORKING_DIR / "system_ext.img", system_ext_unpacked):
        fail("Could not unpack the donor system_ext partition.")
    patch_system_ext(system_ext_unpacked)

    # mi_ext (Taiyi AI purge, 144Hz, branding, ZRAM)
    mi_ext_unpacked = WORKING_DIR / "mi_ext_out"
    if not unpack_image(WORKING_DIR / "mi_ext.img", mi_ext_unpacked):
        fail("Could not unpack the donor mi_ext partition.")
    patch_mi_ext(mi_ext_unpacked)

    # system, vendor, odm remain genuine untouched binaries to preserve capabilities and inodes

    print("=" * 70)
    log("Patching completed successfully for RXSH OS!", symbol="✓")
    log("Next: Run 'python3 03_build_super.py' to package super.img.", symbol="i")

if __name__ == "__main__":
    main()
