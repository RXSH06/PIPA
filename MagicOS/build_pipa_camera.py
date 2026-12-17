#!/usr/bin/env python3
"""Bundle the verified HyperOS Camera app and JNI library in PIPA MagicOS."""

import argparse
import configparser
import hashlib
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from build_pipa_compat import read_erofs
from build_pipa_magicos import BUILD_DIR, REFERENCE, TOOLS, pack_super
from build_pipa_tuned import PANEL_CONFIG, PANEL_XML, add_tar_directory, apply_layer, directory_metadata
from erofs_compat import Image


LIBRARY_NAME = "libcamera_algoup_jni.xiaomi.so"
LIBRARY_PATH = f"/system/lib64/{LIBRARY_NAME}"
NAMESPACE_PATH = "/system/etc/public.libraries-xiaomi.txt"
APK_PATH = "/system/app/HyperOSCamera/HyperOSCamera.apk"
APK_SHA256 = "16dbfea7756aa714c3662515a94f206a0cbcb33d3e860653c2def8f1344ec8cf"
DONOR_SHA256 = "f88381ea9b18a6dc2d60dae4a1bea167b97c00877b50c3633dfeb7d202773ec9"
BUFFER_LOCK_SYMBOL = (
    b"_ZN7android19lockImageFromBufferENS_2spINS_13GraphicBufferEEEjRKNS_4RectEi"
    b"PNS_11CpuConsumer12LockedBufferE"
)


def adapt_library(source, media_jni):
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != DONOR_SHA256:
        raise ValueError("Unexpected Xiaomi camera JNI build")
    original = BUFFER_LOCK_SYMBOL + b"b\0"
    if data.count(original) != 1 or BUFFER_LOCK_SYMBOL + b"\0" not in media_jni:
        raise ValueError("The Xiaomi importer and installed Android buffer API do not match")
    # The verified Xiaomi caller passes false in the argument omitted by MagicOS.
    return data.replace(original, BUFFER_LOCK_SYMBOL + b"\0\0")


def prepare_system(system, library, apk, stage):
    content = adapt_library(library, read_erofs(system, "/system/lib64/libmedia_jni_utils.so"))
    with apk.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != APK_SHA256:
            raise ValueError("Unexpected HyperOS Camera APK")
    files = {
        LIBRARY_PATH: (content, "system_lib_file"),
        NAMESPACE_PATH: (f"{LIBRARY_NAME}\n".encode(), "system_file"),
    }
    if any(read_erofs(system, path, optional=True) is not None for path in (*files, APK_PATH)):
        raise ValueError("The base already has a bundled Xiaomi camera")
    delta = stage / "camera.tar"
    with system.open("rb") as raw, tarfile.open(delta, "w", format=tarfile.PAX_FORMAT) as tar:
        fs = Image(raw)
        directories = ("/", "/system", "/system/app", "/system/etc", "/system/lib64")
        before = {path: directory_metadata(fs, path) for path in directories}
        for path, metadata in before.items():
            add_tar_directory(tar, path, metadata)
        for path, (data, label) in files.items():
            entry = tarfile.TarInfo(path.lstrip("/"))
            entry.mode = 0o644
            entry.size = len(data)
            entry.pax_headers["SCHILY.xattr.security.selinux"] = f"u:object_r:{label}:s0\0"
            tar.addfile(entry, BytesIO(data))
        add_tar_directory(tar, "/system/app/HyperOSCamera", before["/system/app"])
        entry = tarfile.TarInfo(APK_PATH.lstrip("/"))
        entry.mode = 0o644
        entry.size = apk.stat().st_size
        entry.pax_headers["SCHILY.xattr.security.selinux"] = "u:object_r:system_file:s0\0"
        with apk.open("rb") as source:
            tar.addfile(entry, source)
    apply_layer(system, delta)
    with system.open("r+b") as raw:
        fs = Image(raw)
        fs.fix(incremental=True)
        for path, expected in before.items():
            if directory_metadata(fs, path) != expected:
                raise ValueError(f"Directory metadata changed at {path}")
    for path, (expected, _) in files.items():
        if read_erofs(system, path) != expected:
            raise ValueError(f"Camera integration verification failed at {path}")
    if hashlib.sha256(read_erofs(system, APK_PATH)).hexdigest() != APK_SHA256:
        raise ValueError("Packaged HyperOS Camera APK hash differs from the signed input")
    subprocess.run([TOOLS / "fsck.erofs", "--extract", system], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("partitions", type=Path, help="Extracted tuned-panel slot-A partitions")
    parser.add_argument("library", type=Path, help="Verified Xiaomi camera JNI library from HyperOS")
    parser.add_argument("apk", type=Path, help="Verified Android 16 HyperOS Camera APK")
    parser.add_argument("--output", type=Path, default=BUILD_DIR / "super-magicos-pipa-camera-system.img")
    args = parser.parse_args()
    parts = args.partitions.resolve()
    image = args.output.absolute()
    if image.exists():
        parser.error(f"Output already exists: {image}")
    if read_erofs(parts / "product_a.img", PANEL_CONFIG) != PANEL_XML:
        parser.error("Expected the verified PIPA panel profile in product")
    with TemporaryDirectory(prefix=".pipa-camera-", dir=image.parent) as directory:
        stage = Path(directory)
        system = stage / "system_a.img"
        subprocess.run(["cp", "--sparse=always", parts / system.name, system], check=True)
        prepare_system(system, args.library, args.apk, stage)
        config = configparser.ConfigParser()
        config.read(BUILD_DIR / "config.ini")
        images = {"system": system, "product": parts / "product_a.img",
                  "system_ext": parts / "system_ext_a.img"}
        images.update({name: REFERENCE / f"{name}_a.img" for name in ("vendor", "odm")})
        pack_super(config["super_partition"], images, image)


if __name__ == "__main__":
    main()
