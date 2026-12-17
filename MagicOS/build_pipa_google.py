#!/usr/bin/env python3
"""Replace optional Honor AI apps with Play Store and Google's voice apps."""

import argparse
import configparser
import hashlib
from pathlib import Path, PurePosixPath
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from build_pipa_debloat import PARTITIONS, remove_apps
from build_pipa_magicos import BUILD_DIR, TOOLS, pack_super
from build_pipa_tuned import add_tar_directory, apply_layer, directory_metadata, inode_at
from erofs_compat import Image


GAPPS_SHA256 = "6929593937cd85541228e4e5db9cbb5455338bf33c75eabf610de632ac155810"
AI_APPS = tuple(map(PurePosixPath, (
    "/system/priv-app/HnYOYOCards",
    "/system/priv-app/HnAppSuggestions",
    "/system/app/HihonorAssistant",
    "/system/priv-app/MagicVoice",
    "/system/app/HnIntelligentMessage",
)))
GAPPS_FILES = {
    "product": (
        "app/SpeechServicesByGoogle/SpeechServicesByGoogle.apk",
        "priv-app/GmsCore/GmsCore.apk",
        "priv-app/GooglePartnerSetup/GooglePartnerSetup.apk",
        "priv-app/Phonesky/Phonesky.apk",
        "priv-app/Velvet/Velvet.apk",
        "etc/default-permissions/default-permissions-google.xml",
        "etc/default-permissions/default-permissions-mtg.xml",
        "etc/permissions/privapp-permissions-google-product.xml",
        "etc/permissions/privapp-permissions-mtg.xml",
        "etc/sysconfig/google-hiddenapi-package-allowlist.xml",
        "etc/sysconfig/google.xml",
        "etc/sysconfig/sysconfig-mtg.xml",
    ),
    "system_ext": (
        "priv-app/GoogleServicesFramework/GoogleServicesFramework.apk",
        "etc/permissions/privapp-permissions-google-system-ext.xml",
    ),
}


def add_google_files(image_path, partition, archive, stage):
    files = tuple(PurePosixPath("/") / path for path in GAPPS_FILES[partition])
    directories = sorted({parent for path in files for parent in path.parents})
    delta = stage / f"{partition}-google.tar"
    original_metadata = {}
    directories_metadata = {}
    with image_path.open("rb") as raw, tarfile.open(delta, "w", format=tarfile.PAX_FORMAT) as tar:
        image = Image(raw)
        for directory in directories:
            try:
                metadata = directory_metadata(image, str(directory))
                original_metadata[directory] = metadata
            except KeyError:
                metadata = directories_metadata[directory.parent]
            directories_metadata[directory] = metadata
            add_tar_directory(tar, str(directory), metadata)
        for path in files:
            try:
                inode_at(image, str(path))
            except KeyError:
                pass
            else:
                raise ValueError(f"{partition} already contains {path}")
            member = archive.getinfo(f"system/{partition}{path}")
            entry = tarfile.TarInfo(str(path).lstrip("/"))
            entry.size = member.file_size
            entry.mode = 0o644
            entry.pax_headers["SCHILY.xattr.security.selinux"] = "u:object_r:system_file:s0\0"
            with archive.open(member) as source:
                tar.addfile(entry, source)

    apply_layer(image_path, delta)
    with image_path.open("r+b") as raw:
        image = Image(raw)
        image.fix(incremental=True)
        for directory, metadata in original_metadata.items():
            if directory_metadata(image, str(directory)) != metadata:
                raise ValueError(f"{partition} directory attributes changed at {directory}")
    for path in files:
        member = f"system/{partition}{path}"
        with archive.open(member) as source:
            expected = hashlib.file_digest(source, "sha256").digest()
        with subprocess.Popen([TOOLS / "dump.erofs", "--cat", f"--path={path}", image_path],
                              stdout=subprocess.PIPE) as reader:
            actual = hashlib.file_digest(reader.stdout, "sha256").digest()
            if reader.wait() != 0 or actual != expected:
                raise ValueError(f"{partition} Google file verification failed at {path}")
    subprocess.run([TOOLS / "fsck.erofs", "--extract", image_path], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("partitions", type=Path, help="Unpacked slot-A PIPA volume-fix image")
    parser.add_argument("gapps", type=Path, help="Verified MindTheGapps 20261023 ARM64 ZIP")
    parser.add_argument("--output", type=Path, default=BUILD_DIR / "super-magicos-pipa-google.img")
    args = parser.parse_args()
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        parser.error(f"Output already exists: {output}")
    with args.gapps.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != GAPPS_SHA256:
            parser.error("Unexpected MindTheGapps archive")

    images = {name: args.partitions / f"{name}_a.img" for name in PARTITIONS}
    settings = configparser.ConfigParser()
    settings.read(BUILD_DIR / "config.ini")
    with TemporaryDirectory(prefix=".pipa-google-", dir=output.parent) as temporary:
        stage = Path(temporary)
        for partition in ("system", *GAPPS_FILES):
            source = images[partition]
            images[partition] = stage / source.name
            subprocess.run(["cp", "--sparse=always", source, images[partition]], check=True)
        remove_apps(images["system"], stage, AI_APPS)
        with ZipFile(args.gapps) as archive:
            for partition in GAPPS_FILES:
                add_google_files(images[partition], partition, archive, stage)
        pack_super(settings["super_partition"], images, output)


if __name__ == "__main__":
    main()
