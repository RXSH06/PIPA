#!/usr/bin/env python3
"""Inspect the MysticGSI donor or package a mounted donor tree for Xiaomi Pad 6."""

import argparse
import configparser
import os
import shutil
import stat
import struct
import subprocess
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

import ext4_export


BUILD_DIR = Path(__file__).resolve().parent
TOOLS = Path(os.environ.get("PIPA_TOOLS_DIR", BUILD_DIR / "tools")).resolve()
REFERENCE = Path(os.environ.get("PIPA_HARDWARE_DIR", BUILD_DIR / "inputs" / "hardware")).resolve()
GSI_FINGERPRINT = "Honor/magic/magic:16/BP2A.250605.031.A2/eng.root:user/dev-keys"
ALIGNMENT = 1024 * 1024
BLOCK_SIZE = 4096
SPLIT_PARTITIONS = ("product", "system_ext")


def align(size, unit):
    return (size + unit - 1) // unit * unit


def image_layout(config, partitions):
    metadata_size = config.getint("metadata_size")
    metadata_slots = config.getint("metadata_slots")
    # liblp reserves 4 KiB, two geometry blocks, and both copies of every slot.
    end = 3 * BLOCK_SIZE + 2 * metadata_size * metadata_slots
    for image in partitions.values():
        end = align(end, ALIGNMENT) + align(image.stat().st_size, BLOCK_SIZE)
    return end


def inspect_archive(archive, config, hardware):
    with ZipFile(archive) as package:
        entry = package.getinfo("system.img")
        with package.open(entry) as image:
            image.read(1024)
            header = image.read(1024)
    if len(header) != 1024 or header[0x38:0x3A] != b"\x53\xef":
        raise ValueError("Expected a raw ext4 system.img in the MysticGSI ZIP")
    block_size = 1024 << struct.unpack_from("<I", header, 0x18)[0]
    blocks = struct.unpack_from("<I", header, 4)[0]
    free_blocks = struct.unpack_from("<I", header, 12)[0]
    incompat = struct.unpack_from("<I", header, 0x60)[0]
    if incompat & 0x80:
        blocks += struct.unpack_from("<I", header, 0x150)[0] << 32
        free_blocks += struct.unpack_from("<I", header, 0x158)[0] << 32
    ext4_size = block_size * blocks
    if ext4_size > entry.file_size:
        raise ValueError("The ZIP member is smaller than its ext4 filesystem")
    super_size = config.getint("super_size")
    hardware_size = sum(image.stat().st_size for image in hardware.values())
    allocated = (blocks - free_blocks) * block_size
    print(f"Donor: {archive.name}\n"
          f"ZIP member: {entry.file_size:,} bytes; ext4 allocated: {allocated:,} bytes\n"
          f"PIPA super: {super_size:,} bytes; vendor + ODM: {hardware_size:,} bytes")
    if allocated + hardware_size > super_size:
        print(f"Allocated ext4 + hardware exceed super by "
              f"{allocated + hardware_size - super_size:,} bytes before alignment. "
              "Repack the MagicOS filesystem with compression.")


def repack(source, directory):
    device = subprocess.check_output(["findmnt", "--noheadings", "--raw", "--output", "SOURCE",
                                      "--mountpoint", str(source)], text=True).strip()
    if not device.startswith("/dev/") or "[" in device:
        raise ValueError("Expected the root of a mounted ext4 image. Use --source-image for the raw image.")
    return repack_ext4(Path(device), directory)


def repack_ext4(source, directory):
    props, *links = ext4_export.debugfs(source, directory, [
        "cat /system/build.prop", *(f"stat /{name}" for name in SPLIT_PARTITIONS)
    ])
    if f"ro.system.build.fingerprint={GSI_FINGERPRINT}".encode() not in props.splitlines():
        raise ValueError("Image does not match this MagicOS MysticGSI build")
    for name, info in zip(SPLIT_PARTITIONS, links):
        if f'Fast link dest: "/system/{name}"'.encode() not in info.splitlines():
            raise ValueError(f"Unexpected MagicOS /{name} mount path")
    entries = ext4_export.scan(source, directory)
    split_paths = {name: PurePosixPath("system", name) for name in SPLIT_PARTITIONS}
    if (PurePosixPath("system/bin/init") not in entries
            or not all(path in entries and stat.S_ISDIR(entries[path].mode)
                       for path in split_paths.values())):
        raise ValueError("MagicOS image is missing init or an embedded partition")

    images = {}
    for name in ("system", *SPLIT_PARTITIONS):
        tar = directory / "payload.tar"
        prefix = split_paths.get(name, PurePosixPath("."))
        print(f"Exporting MagicOS {name} with original inode metadata", flush=True)
        # PIPA first-stage fstab needs real root mount directories, as on RXSH.
        mountpoints = SPLIT_PARTITIONS if name == "system" else ()
        ext4_export.make_tar(source, entries, tar, prefix, mountpoints)
        image = directory / f"{name}.img"
        mount = "/" if name == "system" else f"/{name}"
        subprocess.run([str(TOOLS / "mkfs.erofs"), "--quiet", "--tar=f", "-zlz4", "--workers=2",
                        f"--mount-point={mount}", str(image), str(tar)], check=True)
        tar.unlink()
        subprocess.run([str(TOOLS / "fsck.erofs"), "--extract", str(image)], check=True)
        if name == "system":
            for target in SPLIT_PARTITIONS:
                dump = [str(TOOLS / "dump.erofs")]
                info = subprocess.check_output([*dump, f"--path=/{target}", str(image)])
                link = subprocess.check_output([*dump, "--cat", f"--path=/system/{target}", str(image)])
                if not any(line.endswith(b" directory") for line in info.splitlines()) or link != f"/{target}".encode():
                    raise ValueError(f"Incorrect PIPA mount layout at /{target}")
        images[name] = image
        print(f"{name}: {image.stat().st_size:,} bytes", flush=True)
    return images


def pack_super(config, partitions, output):
    size = config.getint("super_size")
    required = image_layout(config, partitions)
    if required > size:
        raise ValueError(f"The repack is {required - size:,} bytes over PIPA's super limit")
    if shutil.disk_usage(output.parent).free < required:
        raise ValueError(f"Output filesystem needs up to {required:,} free bytes for super")
    group = config["super_group"]
    cmd = [str(TOOLS / "lpmake"), "--metadata-size", config["metadata_size"],
           "--metadata-slots", config["metadata_slots"], "--super-name", config["super_name"],
           "--device", f'{config["super_name"]}:{size}', "--group", f"{group}:{size}", "--sparse"]
    if config.getboolean("virtual_ab"):
        cmd.append("--virtual-ab")
    for name, image in partitions.items():
        partition_size = align(image.stat().st_size, BLOCK_SIZE)
        cmd += ["--partition", f"{name}_a:readonly:{partition_size}:{group}",
                "--image", f"{name}_a={image}"]
    with tempfile.TemporaryDirectory(prefix=".magicos-super-", dir=output.parent) as tmp:
        candidate = Path(tmp) / output.name
        subprocess.run([*cmd, "--output", str(candidate)], check=True)
        with candidate.open("rb") as image:
            magic, _, _, _, _, block_size, blocks, _, _ = struct.unpack("<I4H4I", image.read(28))
        if magic != 0xED26FF3A or block_size * blocks != size:
            raise ValueError("lpmake did not produce a sparse image for the expected super size")
        # Publish atomically without overwriting an existing build.
        output.hardlink_to(candidate)
    print(f"Experimental build: {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "With no build option, inspect the donor and PIPA size budget. To build, use the ZIP "
        "directly or supply its unpacked ext4 image or read-only mount. Put scratch and output "
        "on a filesystem with sufficient space. "
        "The output is an experimental slot-A super image. This script never flashes a device."))
    parser.add_argument("--archive", type=Path, help="override the MysticGSI ZIP in Magic_os_port")
    source_group = parser.add_mutually_exclusive_group()
    source_group.add_argument("--build-from-archive", action="store_true", help="unpack the MysticGSI ZIP and build")
    source_group.add_argument("--source-tree", type=Path, help="read-only mount of the complete MysticGSI filesystem")
    source_group.add_argument("--source-image", type=Path, help="unpacked raw ext4 system.img")
    parser.add_argument("--scratch", type=Path, default=BUILD_DIR, help="directory for intermediate EROFS images")
    parser.add_argument("--output", type=Path, default=BUILD_DIR / "super-magicos-pipa-mountfix.img")
    args = parser.parse_args()
    archives = [args.archive] if args.archive else sorted((BUILD_DIR / "Magic_os_port").glob("*.zip"))
    if len(archives) != 1:
        parser.error("Expected one MysticGSI archive or an explicit --archive")
    ini = configparser.ConfigParser()
    ini.read(BUILD_DIR / "config.ini")
    config = ini["super_partition"]
    hardware = {name: REFERENCE / f"{name}_a.img" for name in ("vendor", "odm")}
    try:
        inspect_archive(archives[0], config, hardware)
        if args.build_from_archive or args.source_tree is not None or args.source_image is not None:
            output = args.output.resolve()
            if output.exists() or args.output.is_symlink():
                raise ValueError(f"Output already exists: {args.output}")
            with tempfile.TemporaryDirectory(prefix="pipa-magicos-", dir=args.scratch) as tmp:
                directory = Path(tmp).resolve()
                if args.build_from_archive:
                    image = directory / "mystic-system.ext4"
                    with ZipFile(archives[0]) as archive:
                        member = archive.getinfo("system.img")
                        if shutil.disk_usage(directory).free < member.file_size:
                            raise ValueError("Insufficient scratch space for the unpacked MysticGSI image")
                        with archive.open(member) as member_data, image.open("xb") as dest:
                            shutil.copyfileobj(member_data, dest, length=8 * 1024 * 1024)
                    partitions = repack_ext4(image, directory)
                elif args.source_image is not None:
                    partitions = repack_ext4(args.source_image.resolve(), directory)
                else:
                    partitions = repack(args.source_tree.resolve(), directory)
                pack_super(config, {**partitions, **hardware}, output)
    except (OSError, ValueError, subprocess.CalledProcessError, BadZipFile, KeyError) as err:
        parser.exit(1, f"{err}\n")


if __name__ == "__main__":
    main()
