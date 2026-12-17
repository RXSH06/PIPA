#!/usr/bin/env python3
"""Build the Pad 6 MagicOS image with 15 media volume steps."""

import argparse
import configparser
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from build_pipa_compat import read_erofs
from build_pipa_debloat import PARTITIONS
from build_pipa_display import replace_file
from build_pipa_magicos import BUILD_DIR, TOOLS, pack_super


VENDOR_PROPS = "/build.prop"
VOLUME_PROPERTIES = (
    (b"ro.config.media_vol_steps=150", b"ro.config.media_vol_steps=15"),
    (b"ro.config.media_vol_default=100", b"ro.config.media_vol_default=10"),
)


def patch_media_volume(vendor):
    original = read_erofs(vendor, VENDOR_PROPS)
    updated = original
    for old, new in VOLUME_PROPERTIES:
        key = old.split(b"=", 1)[0] + b"="
        entries = [line for line in updated.splitlines() if line.startswith(key)]
        if entries != [old]:
            raise ValueError(f"Unexpected value or duplicate definition for {key.decode()[:-1]}")
        updated = updated.replace(old + b"\n", new + b"\n", 1)
    replace_file(vendor, VENDOR_PROPS, original, updated)
    subprocess.run([TOOLS / "fsck.erofs", "--extract", vendor], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("partitions", type=Path, help="Unpacked slot-A PIPA debloated image")
    parser.add_argument("--output", type=Path, default=BUILD_DIR / "super-magicos-pipa-volume.img")
    args = parser.parse_args()
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        parser.error(f"Output already exists: {output}")

    images = {name: args.partitions / f"{name}_a.img" for name in PARTITIONS}
    settings = configparser.ConfigParser()
    settings.read(BUILD_DIR / "config.ini")
    with TemporaryDirectory(prefix=".pipa-volume-", dir=output.parent) as temporary:
        vendor = Path(temporary) / "vendor_a.img"
        shutil.copyfile(images["vendor"], vendor)
        patch_media_volume(vendor)
        images["vendor"] = vendor
        pack_super(settings["super_partition"], images, output)


if __name__ == "__main__":
    main()
