#!/usr/bin/env python3
"""Remove HiBoard and Honor Associate Assistant from the PIPA QCC build."""

import argparse
import configparser
from io import BytesIO
from pathlib import Path, PurePosixPath
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from build_pipa_compat import read_erofs
from build_pipa_magicos import BUILD_DIR, TOOLS, pack_super
from build_pipa_qcc import ENABLE_PIPA, INIT_RC
from build_pipa_tuned import add_tar_directory, apply_layer, directory_metadata, inode_at
from erofs_compat import Image


REMOVED_APPS = (
    PurePosixPath("/system/priv-app/HiBoard"),
    PurePosixPath("/product_h/app/HnAssociateAssistant"),
)
PARTITIONS = ("system", "product", "system_ext", "vendor", "odm")


def remove_apps(system, stage, apps=REMOVED_APPS):
    directories = sorted({parent for app in apps for parent in app.parents})
    delta = stage / "remove-apps.tar"
    with system.open("rb") as raw, tarfile.open(delta, "w", format=tarfile.PAX_FORMAT) as tar:
        image = Image(raw)
        metadata = {path: directory_metadata(image, str(path)) for path in directories}
        expected = {
            path: set(dict(image.children(inode_at(image, str(path))))) for path in directories
        }
        for app in apps:
            apk = app / f"{app.name}.apk"
            inode_at(image, str(apk))
            expected[app.parent].remove(app.name)
        for path, attributes in metadata.items():
            add_tar_directory(tar, str(path), attributes)
        for app in apps:
            whiteout = app.with_name(f".wh.{app.name}")
            tar.addfile(tarfile.TarInfo(str(whiteout).lstrip("/")), BytesIO())

    apply_layer(system, delta)
    with system.open("r+b") as raw:
        image = Image(raw)
        image.fix(incremental=True)
        for path, attributes in metadata.items():
            if directory_metadata(image, str(path)) != attributes:
                raise ValueError(f"Directory metadata changed at {path}")
            children = set(dict(image.children(inode_at(image, str(path)))))
            if children != expected[path]:
                raise ValueError(f"Unexpected directory entries at {path}")
    subprocess.run([TOOLS / "fsck.erofs", "--extract", system], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("partitions", type=Path, help="Unpacked slot-A PIPA QCC image")
    parser.add_argument("--output", type=Path, default=BUILD_DIR / "super-magicos-pipa-debloat.img")
    args = parser.parse_args()
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        parser.error(f"Output already exists: {output}")

    images = {name: args.partitions / f"{name}_a.img" for name in PARTITIONS}
    if ENABLE_PIPA not in read_erofs(images["system_ext"], INIT_RC):
        parser.error("The base image does not contain the PIPA QCC startup fix")
    settings = configparser.ConfigParser()
    settings.read(BUILD_DIR / "config.ini")
    with TemporaryDirectory(prefix=".pipa-debloat-", dir=output.parent) as temporary:
        stage = Path(temporary)
        system = stage / "system_a.img"
        subprocess.run(["cp", "--sparse=always", images["system"], system], check=True)
        remove_apps(system, stage)
        images["system"] = system
        pack_super(settings["super_partition"], images, output)


if __name__ == "__main__":
    main()
