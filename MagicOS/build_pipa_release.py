#!/usr/bin/env python3
"""Build a MagicOS release candidate from the pinned donor and patch inputs."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from build_pipa_magicos import BUILD_DIR, REFERENCE, TOOLS


PARTITIONS = ("system_a", "system_ext_a", "product_a", "vendor_a", "odm_a")


def build(args, scratch):
    image = scratch / "previous.img"
    raw = scratch / "super.raw"
    parts = scratch / "parts"
    parts.mkdir()
    subprocess.run(
        [sys.executable, BUILD_DIR / "build_pipa_magicos.py", "--archive", args.archive,
         "--build-from-archive", "--scratch", scratch, "--output", image],
        check=True,
    )
    stages = (
        ("compat", ["--secilc", args.secilc]),
        ("tuned", ["--smali-classpath", args.smali_classpath]),
        ("camera", [args.camera_jni, args.camera_apk]),
        ("display", ["--aapt2", args.aapt2, "--framework", args.framework,
                     "--apksigner-classpath", args.apksigner_classpath, "--key", args.key,
                     "--cert", args.cert]),
        ("qcc", ["--hyperos-system-ext", args.hyperos_system_ext]),
        ("debloat", []),
        ("volume", []),
        ("google", [args.gapps]),
        ("google_network", [args.network_helper]),
    )
    for stage, options in stages:
        print(f"Building MagicOS stage {stage}", flush=True)
        subprocess.run([TOOLS / "simg2img", image, raw], check=True)
        selectors = [flag for partition in PARTITIONS for flag in ("-p", partition)]
        subprocess.run([TOOLS / "lpunpack", *selectors, raw, parts], check=True)
        raw.unlink()
        image.unlink()
        output = args.output if stage == "google_network" else image
        builder = BUILD_DIR / f"build_pipa_{stage}.py"
        subprocess.run([sys.executable, builder, parts, *options, "--output", output], check=True)
        for partition in PARTITIONS:
            (parts / f"{partition}.img").unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("archive", "camera-jni", "camera-apk", "framework", "key", "cert",
                   "hyperos-system-ext", "gapps", "network-helper", "output"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--aapt2", default="aapt2")
    parser.add_argument("--secilc", default="secilc")
    parser.add_argument("--smali-classpath", required=True)
    parser.add_argument("--apksigner-classpath", required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error(f"Output already exists: {args.output}")
    if not args.output.parent.is_dir():
        parser.error(f"Create the output directory first: {args.output.parent}")
    for name in ("archive", "camera_jni", "camera_apk", "framework", "key", "cert",
                 "hyperos_system_ext", "gapps", "network_helper"):
        if not getattr(args, name).is_file():
            parser.error(f"Missing --{name.replace('_', '-')}: {getattr(args, name)}")
    for path in [*(REFERENCE / f"{name}_a.img" for name in ("vendor", "odm")),
                 *(TOOLS / name for name in ("simg2img", "lpunpack", "lpmake", "mkfs.erofs",
                                             "dump.erofs", "fsck.erofs"))]:
        if not path.is_file():
            parser.error(f"Missing build dependency: {path}")
    for command in ("java", "patch", "debugfs", args.aapt2, args.secilc):
        if not shutil.which(command):
            parser.error(f"Missing executable: {command}")
    with TemporaryDirectory(prefix="pipa-magicos-", dir=args.scratch) as directory:
        build(args, Path(directory))


if __name__ == "__main__":
    main()
