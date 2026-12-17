#!/usr/bin/env python3
"""Build a PIPA display update from the camera-enabled MagicOS image."""

import argparse
import configparser
import hashlib
from io import BytesIO
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from build_pipa_camera import APK_PATH, APK_SHA256
from build_pipa_compat import read_erofs
from build_pipa_magicos import BUILD_DIR, REFERENCE, TOOLS, pack_super
from build_pipa_tuned import PANEL_CONFIG, PANEL_XML, add_tar_directory, apply_layer
from build_pipa_tuned import directory_metadata, inode_at
from erofs_compat import Image


DEFAULT_DENSITY = 350
SYSTEM_PROPS = "/system/build.prop"
OVERLAYS = {
    "PipaDisplaySize": ("com.android.settings", "values", {
        "fraction/display_density_max_scale": "107.6%",
        "fraction/display_density_min_scale": "90%",
        "fraction/display_density_min_scale_interval": "2.2%",
    }),
    "PipaControlCenter": ("com.android.systemui", "values-sw600dp", {
        "dimen/control_center_width_common": "320dp",
        "dimen/control_qs_center_width_common": "327dp",
    }),
}


def compile_overlay(name, target, qualifier, resources, args, stage):
    directory = stage / name
    values = directory / "res" / qualifier
    values.mkdir(parents=True)
    (values / "display.xml").write_text("<resources>\n" + "".join(
        f'    <{kind} name="{resource}">{value}</{kind}>\n'
        for key, value in resources.items() for kind, resource in [key.split("/")]
    ) + "</resources>\n")
    manifest = directory / "AndroidManifest.xml"
    manifest.write_text(f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="org.pipa.display.{name.lower()}">
    <overlay android:targetPackage="{target}" android:isStatic="true" android:priority="200" />
    <application android:hasCode="false" />
</manifest>
''')
    compiled = directory / "resources.zip"
    unsigned = directory / "unsigned.apk"
    apk = directory / f"{name}.apk"
    subprocess.run([args.aapt2, "compile", "--dir", directory / "res", "-o", compiled], check=True)
    subprocess.run([args.aapt2, "link", "-I", args.framework, "--manifest", manifest,
                    "--min-sdk-version", "30", "--target-sdk-version", "35",
                    "-o", unsigned, compiled], check=True)
    signer = ["java", "-cp", args.apksigner_classpath, "com.android.apksigner.ApkSignerTool"]
    subprocess.run([*signer, "sign", "--key", args.key, "--cert", args.cert,
                    "--out", apk, unsigned], check=True)
    subprocess.run([*signer, "verify", apk], check=True)
    return apk.read_bytes()


def replace_file(partition, path, original, updated):
    if read_erofs(partition, path) != original:
        raise ValueError(f"Unexpected base contents at {path}")
    with partition.open("r+b") as raw:
        fs = Image(raw)
        fs.store_flat(inode_at(fs, path), updated)
        fs.update_superblock()
    if read_erofs(partition, path) != updated:
        raise ValueError(f"Replacement failed at {path}")


def add_overlays(product, overlays, stage):
    delta = stage / "display-overlays.tar"
    with product.open("rb") as raw, tarfile.open(delta, "w", format=tarfile.PAX_FORMAT) as tar:
        fs = Image(raw)
        root = directory_metadata(fs, "/")
        etc = directory_metadata(fs, "/etc")
        if "overlay" in dict(fs.children(fs.inode(fs.root))):
            raise ValueError("Expected the PIPA product partition without an overlay directory")
        add_tar_directory(tar, "/", root)
        add_tar_directory(tar, "/overlay", etc)
        for name, data in overlays.items():
            member = tarfile.TarInfo(f"overlay/{name}.apk")
            member.size = len(data)
            member.mode = 0o644
            member.pax_headers["SCHILY.xattr.security.selinux"] = etc[-1].decode()
            tar.addfile(member, BytesIO(data))
    apply_layer(product, delta)
    with product.open("r+b") as raw:
        fs = Image(raw)
        fs.fix(incremental=True)
        if directory_metadata(fs, "/") != root:
            raise ValueError("Product root metadata changed")
    for name, data in overlays.items():
        if read_erofs(product, f"/overlay/{name}.apk") != data:
            raise ValueError(f"Overlay verification failed for {name}")


def build(args, stage):
    parts = args.partitions.resolve()
    system = stage / "system_a.img"
    product = stage / "product_a.img"
    for partition in (system, product):
        subprocess.run(["cp", "--sparse=always", parts / partition.name, partition], check=True)
    if hashlib.sha256(read_erofs(system, APK_PATH)).hexdigest() != APK_SHA256:
        raise ValueError("Expected the camera-enabled PIPA build")

    props = read_erofs(system, SYSTEM_PROPS)
    if b"ro.sf.lcd_density=400\n" not in props or b"ro.sf.real_lcd_density=" in props:
        raise ValueError("Unexpected MagicOS logical density properties")
    replace_file(system, SYSTEM_PROPS, props, props.rstrip(b"\n") +
                 f"\nro.sf.real_lcd_density={DEFAULT_DENSITY}\n".encode())

    # Keep the compositor's global idle timer. This panel exposes fixed refresh modes.
    config = re.sub(rb"    <idleScreenRefreshRateTimeout>.*?</idleScreenRefreshRateTimeout>\n",
                    b"", PANEL_XML, count=1, flags=re.DOTALL)
    config = config.replace(b"<density>400</density>", f"<density>{DEFAULT_DENSITY}</density>".encode())
    replace_file(product, PANEL_CONFIG, PANEL_XML, config)
    overlays = {name: compile_overlay(name, *spec, args, stage) for name, spec in OVERLAYS.items()}
    add_overlays(product, overlays, stage)
    if read_erofs(product, PANEL_CONFIG) != config:
        raise ValueError("Panel configuration changed while adding overlays")
    for partition in (system, product):
        subprocess.run([TOOLS / "fsck.erofs", "--extract", partition], check=True)

    settings = configparser.ConfigParser()
    settings.read(BUILD_DIR / "config.ini")
    images = {"system": system, "product": product, "system_ext": parts / "system_ext_a.img"}
    images.update({name: REFERENCE / f"{name}_a.img" for name in ("vendor", "odm")})
    pack_super(settings["super_partition"], images, args.output.absolute())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("partitions", type=Path, help="Unpacked camera-enabled slot-A partitions")
    parser.add_argument("--aapt2", type=Path, required=True)
    parser.add_argument("--framework", type=Path, required=True, help="MagicOS framework-res.apk")
    parser.add_argument("--apksigner-classpath", required=True)
    parser.add_argument("--key", type=Path, required=True, help="Overlay signing key in PKCS#8 format")
    parser.add_argument("--cert", type=Path, required=True, help="Overlay signing certificate")
    parser.add_argument("--output", type=Path, default=BUILD_DIR / "super-magicos-pipa-display.img")
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"Output already exists: {args.output}")
    with TemporaryDirectory(prefix=".pipa-display-", dir=args.output.absolute().parent) as temporary:
        build(args, Path(temporary))


if __name__ == "__main__":
    main()
