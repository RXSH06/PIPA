#!/usr/bin/env python3
"""
Xiaomi Pad 6 (pipa) HyperOS 3 Port Suite
Script 03: Rebuild Dynamic Partitions (super.img)
Builds RXSH OS (By Rishi) Dynamic Super Partition
"""

import os
import shlex
import sys
import shutil
import configparser
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "config.ini"
WORKING_DIR = BASE_DIR / "working"
OUTPUT_DIR = BASE_DIR / "output"
TOOLS_DIR = Path(os.environ.get("PIPA_TOOLS_DIR", BASE_DIR / "tools")).resolve()
BUILD_DIR = BASE_DIR / "rxsh_os_build"

os.environ["PATH"] = f"{TOOLS_DIR}:{os.environ.get('PATH', '')}"
os.environ["LD_LIBRARY_PATH"] = f"{TOOLS_DIR}/lib:{os.environ.get('LD_LIBRARY_PATH', '')}"

def log(msg, symbol="*"):
    print(f"[{symbol}] {msg}")

def load_config():
    config = configparser.ConfigParser()
    config.read(CONFIG_FILE)
    return config

def repack_partition(part_name, folder_path, out_img_path, file_contexts):
    """Repack directory into EROFS with root ownership, correct mount point, and SELinux contexts."""
    mkfs_bin = TOOLS_DIR / "mkfs.erofs"
    log(f"Compiling {part_name} into EROFS image: {out_img_path.name}...")

    cmd = [
        str(mkfs_bin),
        "-z", "lz4",
        "--all-root",
        f"--mount-point=/{part_name}",
        "-T", "1230768000"
    ]
    if file_contexts and file_contexts.exists():
        cmd.append(f"--file-contexts={file_contexts}")

    cmd.extend([str(out_img_path), str(folder_path)])

    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if res.returncode == 0:
        log(f"Repacked {part_name} successfully ({out_img_path.stat().st_size:,} bytes).", symbol="✓")
        return True
    else:
        log(f"mkfs.erofs failed on {part_name}: {res.stderr.decode()}", symbol="!")
        return False

def main():
    print("=" * 70)
    print("  RXSH OS Port Suite - 03: Super Image Builder")
    print("  Target: Xiaomi Pad 6 (pipa) | Dynamic Super Partition")
    print("=" * 70)

    config = load_config()
    super_conf = config["super_partition"]

    super_size = int(super_conf.get("super_size", "9126805504"))
    metadata_size = super_conf.get("metadata_size", "65536")
    metadata_slots = super_conf.get("metadata_slots", "3")
    super_group = super_conf.get("super_group", "qti_dynamic_partitions_a")
    virtual_ab = super_conf.getboolean("virtual_ab", True)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    super_output = OUTPUT_DIR / "super.img"

    # Context file
    file_contexts = BUILD_DIR / "combined_file_contexts"

    partitions_to_pack = ["system", "system_ext", "product", "mi_ext", "vendor", "odm"]
    partition_images = {}
    total_parts_size = 0

    log("Resolving partition images for RXSH OS super.img:")
    for part in partitions_to_pack:
        folder_unpacked = WORKING_DIR / f"{part}_out"
        repacked_img = WORKING_DIR / f"{part}_repacked.img"
        raw_img = WORKING_DIR / f"{part}.img"

        # If the partition directory was modified, repack it
        if folder_unpacked.exists():
            if repack_partition(part, folder_unpacked, repacked_img, file_contexts):
                target_img = repacked_img
            else:
                log(f"Fatal error repacking {part}!", symbol="!")
                sys.exit(1)
        elif raw_img.exists():
            target_img = raw_img
        else:
            log(f"Partition {part} not found in working directory!", symbol="!")
            sys.exit(1)

        size = target_img.stat().st_size
        # Align size to 4096 bytes
        if size % 4096 != 0:
            size = ((size // 4096) + 1) * 4096

        partition_images[part] = (target_img, size)
        total_parts_size += size
        log(f"  - {part:<12} image: {target_img.name} | size: {size:,} bytes ({size / (1024*1024):.2f} MB)")

    log(f"Total dynamic partition payload size: {total_parts_size:,} bytes ({total_parts_size / (1024*1024*1024):.2f} GB)")
    log(f"Target super partition maximum capacity: {super_size:,} bytes ({super_size / (1024*1024*1024):.2f} GB)")

    if total_parts_size > super_size:
        log("ERROR: Partition images exceed super partition capacity!", symbol="!")
        sys.exit(1)

    lpmake_bin = TOOLS_DIR / "lpmake"
    cmd = [
        str(lpmake_bin),
        "--metadata-size", str(metadata_size),
        "--super-name", "super",
        "--metadata-slots", str(metadata_slots),
        "--device", f"super:{super_size}",
        "--group", f"{super_group}:{super_size}"
    ]

    for part, (img_path, size) in partition_images.items():
        cmd.extend([
            "--partition", f"{part}_a:readonly:{size}:{super_group}",
            "--image", f"{part}_a={img_path}"
        ])

    if virtual_ab:
        cmd.append("--virtual-ab")

    cmd.append("--sparse")
    cmd.extend(["--output", str(super_output)])

    # Also save build script for reference
    build_script = OUTPUT_DIR / "build_super.sh"
    cmd_str = " \\\n  ".join(shlex.quote(argument) for argument in cmd)
    message = shlex.quote(f"✓ super.img generated at {super_output}")
    build_script.write_text(f"#!/usr/bin/env bash\nset -e\n\n{cmd_str}\n\necho {message}\n")
    build_script.chmod(0o755)

    log("Executing lpmake to compile sparse super.img...")
    res = subprocess.run(cmd)
    if res.returncode == 0:
        log(f"RXSH OS super.img generated successfully at: {super_output}", symbol="✓")
        # Symlink to super_rxsh.img without duplicating disk space
        rxsh_link = OUTPUT_DIR / "super_rxsh.img"
        if rxsh_link.exists() or rxsh_link.is_symlink():
            rxsh_link.unlink()
        rxsh_link.symlink_to("super.img")

        # Clean up temporary repacked and unpacked files to conserve disk space
        for part in ["product", "system_ext", "mi_ext"]:
            unpacked_dir = WORKING_DIR / f"{part}_out"
            repacked_img = WORKING_DIR / f"{part}_repacked.img"
            if unpacked_dir.exists():
                shutil.rmtree(unpacked_dir, ignore_errors=True)
            if repacked_img.exists():
                repacked_img.unlink(missing_ok=True)
        log("Cleaned up temporary working unpack directories to conserve disk space.", symbol="✓")
    else:
        log(f"lpmake failed with exit code: {res.returncode}", symbol="!")
        sys.exit(res.returncode)

    print("=" * 70)

if __name__ == "__main__":
    main()
