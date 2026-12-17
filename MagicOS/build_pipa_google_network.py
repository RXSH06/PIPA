#!/usr/bin/env python3
"""Run the RN10 Pro Google Play Services network fix at Pad 6 boot."""

import argparse
import configparser
import hashlib
from io import BytesIO
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from build_pipa_compat import read_erofs
from build_pipa_debloat import PARTITIONS
from build_pipa_magicos import BUILD_DIR, TOOLS, pack_super
from build_pipa_tuned import add_tar_directory, apply_layer, directory_metadata
from erofs_compat import Image


POLICY_DIR = "/system/etc/pipa-google-network"
INIT_PATH = "/system/etc/init/pipa-google-network.rc"
HELPER_SHA256 = "0389458de8fcf7ba280e055d9b83f00f17cf97494cf68a0ca86217bdaa4d3232"
INIT_RULE = (
    "on property:sys.boot_completed=1\n"
    f"    exec_background u:r:su:s0 root root -- /system/bin/sh {POLICY_DIR}/service.sh\n"
).encode()


def add_boot_policy(system, helper, stage):
    script = BUILD_DIR / "patches/google_network/service.sh"
    payloads = {
        INIT_PATH: INIT_RULE,
        f"{POLICY_DIR}/service.sh": script.read_bytes(),
        f"{POLICY_DIR}/gms-policy-helper.jar": helper,
    }
    delta = stage / "google-network.tar"
    with system.open("rb") as raw, tarfile.open(delta, "w", format=tarfile.PAX_FORMAT) as tar:
        image = Image(raw)
        metadata = {
            path: directory_metadata(image, path) for path in ("/", "/system", "/system/etc",
                                                               "/system/etc/init")
        }
        for path, attributes in metadata.items():
            add_tar_directory(tar, path, attributes)
        add_tar_directory(tar, POLICY_DIR, metadata["/system/etc"])
        for path, data in payloads.items():
            if read_erofs(system, path, optional=True) is not None:
                raise ValueError(f"The base image already contains {path}")
            entry = tarfile.TarInfo(path.lstrip("/"))
            entry.mode = 0o644
            entry.size = len(data)
            entry.pax_headers["SCHILY.xattr.security.selinux"] = "u:object_r:system_file:s0\0"
            tar.addfile(entry, BytesIO(data))
    apply_layer(system, delta)
    with system.open("r+b") as raw:
        image = Image(raw)
        image.fix(incremental=True)
        for path, attributes in metadata.items():
            if directory_metadata(image, path) != attributes:
                raise ValueError(f"Directory metadata changed at {path}")
    for path, data in payloads.items():
        if read_erofs(system, path) != data:
            raise ValueError(f"Incorrect packed contents at {path}")
    subprocess.run([TOOLS / "fsck.erofs", "--extract", system], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("partitions", type=Path, help="Unpacked slot-A PIPA Google image")
    parser.add_argument("helper", type=Path, help="The RN10 Pro gms-policy-helper.jar")
    parser.add_argument("--output", type=Path, default=BUILD_DIR / "super-magicos-pipa-google-network.img")
    args = parser.parse_args()
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        parser.error(f"Output already exists: {output}")
    helper = args.helper.read_bytes()
    if hashlib.sha256(helper).hexdigest() != HELPER_SHA256:
        parser.error("Unexpected Google network policy helper")
    images = {name: args.partitions / f"{name}_a.img" for name in PARTITIONS}
    if read_erofs(images["product"], "/etc/sysconfig/google.xml", optional=True) is None:
        parser.error("The base image is missing its Google configuration")

    settings = configparser.ConfigParser()
    settings.read(BUILD_DIR / "config.ini")
    with TemporaryDirectory(prefix=".pipa-gms-network-", dir=output.parent) as temporary:
        stage = Path(temporary)
        system = stage / "system_a.img"
        subprocess.run(["cp", "--sparse=always", images["system"], system], check=True)
        add_boot_policy(system, helper, stage)
        images["system"] = system
        pack_super(settings["super_partition"], images, output)


if __name__ == "__main__":
    main()
