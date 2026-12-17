#!/usr/bin/env python3
"""Apply the RN10PRO MagicOS boot fixes to extracted PIPA mount-fix partitions."""

import argparse
import configparser
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_pipa_magicos import BUILD_DIR, GSI_FINGERPRINT, REFERENCE, TOOLS, pack_super
from erofs_compat import Image


POLICY_DIR = "/etc/selinux"
VENDOR_POLICY = f"{POLICY_DIR}/vendor_sepolicy.cil"


def read_erofs(image, path, optional=False):
    result = subprocess.run([str(TOOLS / "dump.erofs"), "--cat", f"--path={path}", str(image)],
                            capture_output=True)
    if optional and not result.stdout and b"read inode failed" in result.stderr:
        return None
    result.check_returncode()
    if b"<E>" in result.stderr:
        raise ValueError(f"{image.name}: {result.stderr.decode(errors='replace').strip()}")
    if not result.stdout and not optional:
        raise ValueError(f"Empty {path} in {image.name}")
    return result.stdout


def policy_inputs(images):
    vendor, odm = images["vendor"], images["odm"]
    mapping = read_erofs(vendor, f"{POLICY_DIR}/plat_sepolicy_vers.txt").decode().strip()
    if mapping != "30.0":
        raise ValueError(f"Expected PIPA vendor policy mapping 30.0, got {mapping}")
    stock_policy = read_erofs(odm, f"{POLICY_DIR}/precompiled_sepolicy")
    magic, label_size = struct.unpack_from("<II", stock_policy)
    if magic != 0xF97CFF8C or stock_policy[8:8 + label_size] != b"SE Linux":
        raise ValueError("Unexpected PIPA kernel policy header")
    version = struct.unpack_from("<I", stock_policy, 8 + label_size)[0]

    locations = (
        ("system", f"/system{POLICY_DIR}/plat_sepolicy.cil", False),
        ("system", f"/system{POLICY_DIR}/mapping/{mapping}.cil", False),
        ("system", f"/system{POLICY_DIR}/mapping/{mapping}.compat.cil", True),
        ("system_ext", f"{POLICY_DIR}/system_ext_sepolicy.cil", True),
        ("system_ext", f"{POLICY_DIR}/mapping/{mapping}.cil", True),
        ("system_ext", f"{POLICY_DIR}/mapping/{mapping}.compat.cil", True),
        ("product", f"{POLICY_DIR}/product_sepolicy.cil", True),
        ("product", f"{POLICY_DIR}/mapping/{mapping}.cil", True),
        ("vendor", f"{POLICY_DIR}/plat_pub_versioned.cil", False),
        ("vendor", VENDOR_POLICY, False),
        ("odm", f"{POLICY_DIR}/odm_sepolicy.cil", True),
    )
    policies = {}
    for partition, path, optional in locations:
        content = read_erofs(images[partition], path, optional)
        if content is not None:
            policies[f"{partition}-{Path(path).name}"] = content.decode()
    return policies, version


def compile_policy(secilc, policies, version, scratch):
    paths = []
    for name, content in policies.items():
        path = scratch / name
        path.write_text(content)
        paths.append(path)
    return subprocess.run([secilc, "-m", "-M", "true", "-G", "-N", "-c", str(version), *paths,
                           "-o", scratch / "sepolicy", "-f", scratch / "file_contexts"],
                          cwd=scratch, capture_output=True, text=True)


def verify_vendor_policy(images, secilc, scratch):
    policies, version = policy_inputs(images)
    print("SELinux inputs:", ", ".join(policies), flush=True)
    compiled = compile_policy(secilc, policies, version, scratch)
    if compiled.returncode:
        raise ValueError(f"The original PIPA policy and MagicOS policy did not compile:\n{compiled.stderr.strip()}")
    print(f"Original PIPA policy compiled at kernel policy version {version}.", flush=True)


def build(parts, secilc, output, scratch):
    donor_partitions = ("system", "product", "system_ext")
    images = {name: parts / f"{name}_a.img" for name in donor_partitions}
    images.update({name: REFERENCE / f"{name}_a.img" for name in ("vendor", "odm")})
    props = read_erofs(images["system"], "/system/build.prop").decode().splitlines()
    if f"ro.system.build.fingerprint={GSI_FINGERPRINT}" not in props:
        raise ValueError("The input partitions do not match the PIPA MysticGSI build")
    for name in ("product", "system_ext"):
        if read_erofs(images["system"], f"/system/{name}") != f"/{name}".encode():
            raise ValueError("The input system does not have the PIPA mount fix")

    verify_vendor_policy(images, secilc, scratch)
    for name in donor_partitions:
        path = images[name]
        with path.open("rb") as handle:
            original = Image(handle).rejected_symlinks()
        if original:
            staged = scratch / path.name
            subprocess.run(["cp", "--sparse=always", path, staged], check=True)
            with staged.open("r+b") as handle:
                if Image(handle).fix() != len(original) or Image(handle).rejected_symlinks():
                    raise ValueError(f"Legacy inline symlinks remain in {name}")
            for link, _, target in original:
                if read_erofs(staged, link) != target:
                    raise ValueError(f"EROFS symlink target changed for {link}")
            path = images[name] = staged
        subprocess.run([str(TOOLS / "fsck.erofs"), "--extract", path], check=True)
        print(f"Verified {name}. Moved {len(original)} legacy inline symlinks.", flush=True)

    config = configparser.ConfigParser()
    config.read(BUILD_DIR / "config.ini")
    pack_super(config["super_partition"], images, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("partitions", type=Path, help="directory containing system_a, product_a and system_ext_a images")
    parser.add_argument("--secilc", default="secilc", help="host SELinux policy compiler")
    parser.add_argument("--output", type=Path, default=BUILD_DIR / "super-magicos-pipa-sweet-compat.img")
    args = parser.parse_args()
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        parser.error(f"Output already exists: {output}")
    try:
        with TemporaryDirectory(prefix=".pipa-compat-", dir=output.parent) as directory:
            build(args.partitions.resolve(), args.secilc, output, Path(directory))
    except (OSError, ValueError, subprocess.CalledProcessError) as err:
        parser.exit(1, f"{err}\n")


if __name__ == "__main__":
    main()
