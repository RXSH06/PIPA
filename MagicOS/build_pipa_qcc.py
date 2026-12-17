#!/usr/bin/env python3
"""Enable the existing HyperOS QCC HIDL service in the Pad 6 MagicOS image."""

import argparse
import configparser
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from build_pipa_compat import read_erofs
from build_pipa_display import replace_file
from build_pipa_magicos import BUILD_DIR, REFERENCE, TOOLS, pack_super


SERVICE = "/bin/qccsyshal@1.2-service"
INIT_RC = "/etc/init/vendor.qti.hardware.qccsyshal@1.2-service.rc"
ENABLE_PIPA = (
    b"on init && property:ro.product.vendor.device=pipa\n"
    b"    enable qccsyshal@1.2-service\n\n"
)
ENABLE_EXISTING_DEVICE = b"on init && property:ro.product.vendor.device=bengal_515\n"


def patch_qcc(image, hyperos):
    if read_erofs(image, SERVICE) != read_erofs(hyperos, SERVICE):
        raise ValueError("MagicOS and HyperOS QCC HIDL executables differ")
    original = read_erofs(image, INIT_RC)
    if (original.count(ENABLE_EXISTING_DEVICE) != 1 or ENABLE_PIPA in original
            or b"    disabled\n    class hal\n" not in original):
        raise ValueError("Expected the MagicOS QCC HIDL init configuration")
    updated = original.replace(ENABLE_EXISTING_DEVICE, ENABLE_PIPA + ENABLE_EXISTING_DEVICE)
    replace_file(image, INIT_RC, original, updated)
    subprocess.run([TOOLS / "fsck.erofs", "--extract", image], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("partitions", type=Path, help="Unpacked MagicOS display slot-A partitions")
    parser.add_argument("--hyperos-system-ext", type=Path,
                        default=BUILD_DIR / "inputs" / "hyperos-system_ext.img")
    parser.add_argument("--output", type=Path, default=BUILD_DIR / "super-magicos-pipa-qcc.img")
    args = parser.parse_args()
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        parser.error(f"Output already exists: {output}")

    settings = configparser.ConfigParser()
    settings.read(BUILD_DIR / "config.ini")
    with TemporaryDirectory(prefix=".pipa-qcc-", dir=output.parent) as temporary:
        system_ext = Path(temporary) / "system_ext_a.img"
        shutil.copyfile(args.partitions / system_ext.name, system_ext)
        patch_qcc(system_ext, args.hyperos_system_ext)
        images = {
            "system": args.partitions / "system_a.img",
            "product": args.partitions / "product_a.img",
            "system_ext": system_ext,
        }
        images.update({name: REFERENCE / f"{name}_a.img" for name in ("vendor", "odm")})
        pack_super(settings["super_partition"], images, output)


if __name__ == "__main__":
    main()
