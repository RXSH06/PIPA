#!/usr/bin/env python3
"""
Xiaomi Pad 6 (pipa) HyperOS Port Suite
Script 01: Extract Base (pipa) & Port (HyperOS 3) ROMs
"""

import os
import sys
import shutil
import zipfile
import tarfile
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

BASE_DIR = Path(__file__).resolve().parent
INPUT_BASE = BASE_DIR / "input_base"
INPUT_PORT = BASE_DIR / "input_port"
EXTRACTED_BASE = BASE_DIR / "extracted_base"
EXTRACTED_PORT = BASE_DIR / "extracted_port"

TARGET_PARTITIONS = {
    "base": ["vendor.img", "odm.img", "boot.img", "dtbo.img", "vendor_boot.img", "vbmeta.img", "vbmeta_system.img"],
    "port": ["system.img", "system_ext.img", "product.img", "mi_ext.img"]
}

def log(msg, symbol="*"):
    print(f"[{symbol}] {msg}")

def check_input_files(folder_path):
    return sorted(f for f in folder_path.glob("*") if f.is_file() and not f.name.startswith("."))

def extract_archive(archive_path, dest_dir):
    log(f"Extracting: {archive_path.name} -> {dest_dir.name}")
    dest_dir.mkdir(parents=True, exist_ok=True)

    suffix = archive_path.suffix.lower()
    if suffix in [".zip"]:
        with zipfile.ZipFile(archive_path, 'r') as zf:
            zf.extractall(dest_dir)
    elif suffix in [".tar", ".gz", ".tgz"]:
        with tarfile.open(archive_path, 'r:*') as tf:
            tf.extractall(dest_dir, filter="data")
    elif suffix == ".bin" and archive_path.name == "payload.bin":
        shutil.copy(archive_path, dest_dir / "payload.bin")
    else:
        # Fallback to 7z if available
        if shutil.which("7z"):
            cmd = ["7z", "x", str(archive_path), f"-o{dest_dir}", "-y"]
            subprocess.run(cmd, check=True)
        else:
            raise RuntimeError(f"Unsupported archive format: {archive_path.name}")

def extract_payload_bin(payload_path, output_dir):
    """Extract partitions from Android OTA payload.bin using payload_dumper if available, or payload-dumper-go"""
    log(f"Processing payload.bin in {payload_path.parent}...")
    output_dir.mkdir(parents=True, exist_ok=True)

    if shutil.which("payload-dumper-go"):
        cmd = ["payload-dumper-go", "-o", str(output_dir), str(payload_path)]
        log("Executing payload-dumper-go...")
        subprocess.run(cmd, check=True)
        return True

    # Check for python payload_dumper
    try:
        import payload_dumper
        log("Found python payload_dumper module.")
        cmd = [sys.executable, "-m", "payload_dumper", "--out", str(output_dir), str(payload_path)]
        subprocess.run(cmd, check=True)
        return True
    except ImportError:
        pass

    log("WARNING: Neither 'payload-dumper-go' nor 'payload_dumper' python module found.", symbol="!")
    log("Install via: pip3 install payload_dumper (or install payload-dumper-go)", symbol="i")
    return False

def scan_and_stage_images(search_dir, target_dir, expected_partitions):
    """Recursively search for target partition image files and stage them."""
    found = {}
    for img_file in search_dir.rglob("*.img"):
        name = img_file.name
        if name in expected_partitions:
            dest_file = target_dir / name
            if name in found:
                raise RuntimeError(f"Multiple archive images found for {name}")
            log(f"Staging partition {name}...")
            shutil.copy2(img_file, dest_file)
            found[name] = dest_file

    payload_bins = list(search_dir.rglob("payload.bin"))
    if payload_bins and len(found) < len(expected_partitions):
        for pb in payload_bins:
            success = extract_payload_bin(pb, target_dir)
            if success:
                for name in expected_partitions:
                    if (target_dir / name).exists():
                        found[name] = target_dir / name
    dynamic = {"vendor.img", "odm.img", "system.img", "system_ext.img", "product.img", "mi_ext.img"}
    missing = sorted((set(expected_partitions) & dynamic) - found.keys())
    super_images = list(search_dir.rglob("super.img"))
    if missing and super_images:
        if len(super_images) != 1:
            raise RuntimeError("Multiple super.img files found in the archive")
        tools = Path(os.environ.get("PIPA_TOOLS_DIR", BASE_DIR / "tools")).resolve()
        with TemporaryDirectory(prefix=".super-", dir=target_dir) as temporary:
            super_image = super_images[0]
            with super_image.open("rb") as source:
                sparse = source.read(4) == b"\x3a\xff\x26\xed"
            if sparse:
                raw = Path(temporary) / "super.raw"
                subprocess.run([tools / "simg2img", super_image, raw], check=True)
                super_image = raw
            subprocess.run([tools / "lpunpack", super_image, temporary], check=True)
            for name in missing:
                for source in (Path(temporary) / name, Path(temporary) / f"{Path(name).stem}_a.img"):
                    if source.is_file() and source.stat().st_size:
                        dest = target_dir / name
                        source.replace(dest)
                        found[name] = dest
                        break
    return found

def main():
    print("=" * 66)
    print("  Xiaomi Pad 6 (pipa) HyperOS 3 Port - ROM Extraction Stage")
    print("=" * 66)

    # 1. Inspect Base ROM (pipa Stock)
    base_files = check_input_files(INPUT_BASE)
    if not base_files:
        log(f"No files found in {INPUT_BASE}.", symbol="!")
        log("Please place your official Xiaomi Pad 6 ('pipa') stock Fastboot or Recovery ROM (.tgz/.zip/payload.bin) inside 'input_base/'.")
        log("Example official base: pipa_global_images_V14.0.x or OS1.0.x (HyperOS 1.0 pipa).")
    else:
        log(f"Found base archive(s): {[f.name for f in base_files]}", symbol="✓")
        if len(base_files) != 1:
            sys.exit("Stage exactly one base archive in input_base/")
        EXTRACTED_BASE.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".archive-", dir=EXTRACTED_BASE) as directory:
            stage_dir = Path(directory)
            extract_archive(base_files[0], stage_dir)
            base_found = scan_and_stage_images(stage_dir, EXTRACTED_BASE, TARGET_PARTITIONS["base"])
        log(f"Base partitions captured: {list(base_found.keys())}", symbol="✓")

    print("-" * 66)

    # 2. Inspect Port ROM (HyperOS 3 Donor Tablet - Xiaomi Pad 6S Pro CN sheng)
    port_files = check_input_files(INPUT_PORT)
    if not port_files:
        log(f"No files found in {INPUT_PORT}.", symbol="!")
        log("Please place your Xiaomi Pad 6S Pro CN ('sheng') HyperOS 3 ROM (.tgz/.zip/payload.bin) inside 'input_port/'.")
        log("Official donor package: sheng_images_OS3.0.306.0.WNXCNXM... or miui_SHENG_OS3.0.306.0.WNXCNXM...zip")
    else:
        log(f"Found port archive(s): {[f.name for f in port_files]}", symbol="✓")
        if len(port_files) != 1:
            sys.exit("Stage exactly one donor archive in input_port/")
        EXTRACTED_PORT.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".archive-", dir=EXTRACTED_PORT) as directory:
            stage_dir = Path(directory)
            extract_archive(port_files[0], stage_dir)
            port_found = scan_and_stage_images(stage_dir, EXTRACTED_PORT, TARGET_PARTITIONS["port"])
        missing = set(TARGET_PARTITIONS["port"]) - port_found.keys()
        if (BASE_DIR / "rxsh_os_build" / "product").is_dir():
            missing.discard("product.img")
        if missing:
            sys.exit(f"Donor archive is missing partitions: {', '.join(sorted(missing))}")
        log(f"Port partitions captured: {list(port_found.keys())}", symbol="✓")

    print("=" * 66)
    if base_files and port_files:
        log("Extraction complete! Proceed to run: python3 02_patch_rom.py", symbol="✓")
    else:
        log("Please place the required ROM packages in input_base/ and input_port/ and re-run this script.", symbol="i")

if __name__ == "__main__":
    main()
