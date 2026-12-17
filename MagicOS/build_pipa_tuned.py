#!/usr/bin/env python3
"""Apply the PIPA boot fixes and tuning to a compatible MagicOS image."""

import argparse
import configparser
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from build_pipa_compat import read_erofs
from build_pipa_magicos import BUILD_DIR, GSI_FINGERPRINT, REFERENCE, TOOLS, pack_super
from erofs_compat import Image


LIGHTS = PurePosixPath("com/android/server/lights")
PRELOAD_WORKERS = (
    "ActualPreloadAppManager$LoadAllPreloadAppListRunnable",
    "FilteredPreloadAppManager$LoadFilteredPreloadRunnable",
)
BOOT_PATCH_DIR = BUILD_DIR / "patches" / "boot"
REMOVED_APPS = ("HnMusicCloudmusic", "HnVideoYouku")
AIR_GESTURE_DISABLED = "v:2.0;u:0;d:0;l:0;r:0;p:0;f:0;h:0;t:0"
PANEL_CONFIG = "/etc/displayconfig/display_port_129.xml"
PANEL_XML = b"""<?xml version="1.0" encoding="utf-8"?>
<displayConfiguration>
    <densityMapping>
        <density>
            <width>1800</width>
            <height>2880</height>
            <density>400</density>
        </density>
    </densityMapping>
    <refreshRate>
        <defaultRefreshRate>0</defaultRefreshRate>
        <defaultPeakRefreshRate>144</defaultPeakRefreshRate>
    </refreshRate>
    <idleScreenRefreshRateTimeout>
        <luxThresholds>
            <point>
                <lux>0</lux>
                <timeout>1000</timeout>
            </point>
        </luxThresholds>
    </idleScreenRefreshRateTimeout>
</displayConfiguration>
"""
NEW_FILES = {
    "/system/etc/displayconfig/default.xml": b"""<?xml version="1.0" encoding="utf-8"?>
<displayConfiguration>
    <refreshRate>
        <defaultRefreshRate>0</defaultRefreshRate>
        <defaultPeakRefreshRate>144</defaultPeakRefreshRate>
    </refreshRate>
</displayConfiguration>
""",
    "/system/etc/init/init.pipa-tuning.rc": b"""on property:sys.boot_completed=1
    stop pipa-boot-logcat
""",
}

DEFAULT_FIELDS = re.compile(
    r"^(\.field (?:\w+ )*static .*?) = (?:false|null|0x0L?|0\.0f)$", re.MULTILINE
)


def inode_at(image, path):
    inode = image.inode(image.root)
    for part in PurePosixPath(path).parts[1:]:
        inode = image.inode(dict(image.children(inode))[part])
    return inode


def directory_metadata(image, path):
    inode = inode_at(image, path)
    if not stat.S_ISDIR(inode.mode) or inode.inode_size != 64:
        raise ValueError(f"Unexpected EROFS directory inode at {path}")
    uid, gid, mtime, mtime_ns = struct.unpack("<IIQI", image.read(inode.offset + 24, 20))
    xattrs = image.read(inode.offset + inode.inode_size, inode.xattr_size)
    name_len, namespace, size = struct.unpack_from("<BBH", xattrs, 12)
    if (xattrs[4] or namespace != 6 or xattrs[16:16 + name_len] != b"selinux"
            or len(xattrs) != (16 + name_len + size + 3) & ~3):
        raise ValueError(f"Unexpected EROFS directory attributes at {path}")
    context = xattrs[16 + name_len:16 + name_len + size]
    return stat.S_IMODE(inode.mode), uid, gid, mtime, mtime_ns, context


def add_tar_directory(tar, path, metadata):
    mode, uid, gid, mtime, mtime_ns, context = metadata
    entry = tarfile.TarInfo(path.lstrip("/") or ".")
    entry.type = tarfile.DIRTYPE
    entry.mode, entry.uid, entry.gid, entry.mtime = mode, uid, gid, mtime
    entry.pax_headers = {"SCHILY.xattr.security.selinux": context.decode(),
                         "mtime": f"{mtime}.{mtime_ns:09d}"}
    tar.addfile(entry)


def apply_layer(image, delta):
    # Serial metadata allocation is needed by the bundled erofs-utils.
    subprocess.run([TOOLS / "mkfs.erofs", "--quiet", "--workers=1", "--preserve-mtime",
                    "--incremental=data", "--tar=f", "--aufs", "--ovlfs-strip=1",
                    "-Elegacy-compress", "-zlz4", image, delta], check=True)


def build_panel_product(origin, stage):
    product = stage / "product-panel.img"
    subprocess.run(["cp", "--sparse=always", origin, product], check=True)
    if read_erofs(product, PANEL_CONFIG, optional=True) is not None:
        raise ValueError("The PIPA panel configuration already exists")
    delta = stage / "product-panel.tar"
    with product.open("rb") as raw, tarfile.open(delta, "w", format=tarfile.PAX_FORMAT) as tar:
        fs = Image(raw)
        metadata = {path: directory_metadata(fs, path) for path in ("/", "/etc")}
        for path, values in metadata.items():
            add_tar_directory(tar, path, values)
        add_tar_directory(tar, "/etc/displayconfig", metadata["/etc"])
        entry = tarfile.TarInfo(PANEL_CONFIG.lstrip("/"))
        entry.mode = 0o644
        entry.size = len(PANEL_XML)
        entry.pax_headers["SCHILY.xattr.security.selinux"] = metadata["/etc"][-1].decode()
        tar.addfile(entry, BytesIO(PANEL_XML))
    apply_layer(product, delta)
    with product.open("r+b") as raw:
        fs = Image(raw)
        fs.fix(incremental=True)
        for path, before in metadata.items():
            if directory_metadata(fs, path) != before:
                raise ValueError(f"Product directory metadata changed at {path}")
    if read_erofs(product, PANEL_CONFIG) != PANEL_XML:
        raise ValueError("Incorrect contents in the PIPA product display configuration")
    subprocess.run([TOOLS / "fsck.erofs", "--extract", product], check=True)
    return product


def create_delta(system, tar_path):
    directories = ("/", "/system", "/system/app", "/system/etc",
                   "/system/etc/displayconfig", "/system/etc/init")
    with system.open("rb") as raw, tarfile.open(tar_path, "w", format=tarfile.PAX_FORMAT) as tar:
        image = Image(raw)
        before = {path: directory_metadata(image, path) for path in directories}
        apps = set(dict(image.children(inode_at(image, "/system/app"))))
        if not set(REMOVED_APPS).issubset(apps):
            raise ValueError("The donor streaming apps are missing")
        for path, metadata in before.items():
            add_tar_directory(tar, path, metadata)

        for path, data in NEW_FILES.items():
            entry = tarfile.TarInfo(path.lstrip("/"))
            entry.mode = 0o644
            entry.size = len(data)
            entry.pax_headers["SCHILY.xattr.security.selinux"] = "u:object_r:system_file:s0\0"
            tar.addfile(entry, BytesIO(data))
        for name in REMOVED_APPS:
            tar.addfile(tarfile.TarInfo(f"system/app/.wh.{name}"), BytesIO())
    return before, apps


def patch_method(path, method, anchor, guard):
    original = path.read_text()
    access = "public" if method.startswith("hn") else "protected"
    start = original.index(f".method {access} {method}\n")
    end = original.index(".end method", start)
    body = original[start:end]
    if body.count(anchor) != 1 or ":pipa_honor_curve" in body:
        raise ValueError(f"Unexpected backlight code in {path.name}::{method}")
    insert = body.index("\n", body.index("    .registers ")) + 1
    path.write_text(original[:start] + body[:insert] + guard + body[insert:] + original[end:])


def apply_boot_fixes(tree):
    fixed = set()
    for patch_file in sorted(BOOT_PATCH_DIR.glob("*.patch")):
        for diff in re.split(r"(?m)(?=^--- )", patch_file.read_text()):
            if not diff:
                continue
            class_name = diff.splitlines()[0].removeprefix("--- ").removesuffix(".original.smali")
            matches = list(tree.rglob(f"{class_name}.smali"))
            if not matches:
                continue
            if len(matches) != 1 or class_name in fixed:
                raise ValueError(f"Ambiguous boot patch target: {class_name}")
            command = ["patch", "--batch", "--forward", "--fuzz=0", "--no-backup-if-mismatch"]
            reverse_check = ["patch", "--force", "--reverse", "--dry-run", "--fuzz=0"]
            already_fixed = subprocess.run(
                [*reverse_check, str(matches[0])], input=diff, text=True, capture_output=True
            )
            if already_fixed.returncode:
                subprocess.run([*command, str(matches[0])], input=diff, text=True, check=True)
            fixed.add(class_name)
    return fixed


def patch_dex(dex, jar_name, stage, classpath, boot_fixes):
    source = stage / f"{jar_name}.dex"
    source.write_bytes(dex)
    tree = stage / f"{jar_name}-smali"
    rebuilt = stage / f"{jar_name}-patched.dex"
    verified = stage / f"{jar_name}-verified"
    baksmali = ["java", "-Xmx4g", "-cp", classpath, "org.jf.baksmali.Main", "disassemble"]
    subprocess.run([*baksmali, source, "-j", "4", "-o", tree], check=True)
    fixed = apply_boot_fixes(tree)
    if fixed & boot_fixes:
        raise ValueError(f"Duplicate boot patch targets in {jar_name}")
    boot_fixes.update(fixed)
    if jar_name == "services-magic.jar":
        patch_method(tree / LIGHTS / "HwLightsService.smali", "mapIntoRealBacklightLevel(FZ)F",
                     "0x431c0000    # 156.0f", """
    iget-boolean v0, p0, Lcom/android/server/lights/LightsService;->mIsHighPrecision:Z
    if-nez v0, :pipa_honor_curve
    return p1

    :pipa_honor_curve
""")
        for worker in PRELOAD_WORKERS:
            preload = tree / "com/android/server/pm" / f"{worker}.smali"
            if ".catch Ljava/util/NoSuchElementException;" not in preload.read_text():
                raise ValueError(f"Missing boot fix for {worker}")
    else:
        light = tree / LIGHTS / "LightsService$LightImpl.smali"
        for method in ("hnMapIntoRealBacklightLevel", "hnMapIntoRealBacklightLevelSdr"):
            patch_method(light, f"{method}(FZZ)F", "->brightnessFloatToFloat10000High(F)F", """
    iget-object v0, p0, Lcom/android/server/lights/LightsService$LightImpl;->this$0:Lcom/android/server/lights/LightsService;
    iget-boolean v0, v0, Lcom/android/server/lights/LightsService;->mIsHighPrecision:Z
    if-nez v0, :pipa_honor_curve
    return p1

    :pipa_honor_curve
""")
    subprocess.run(["java", "-Xmx4g", "-cp", classpath, "org.jf.smali.Main", "assemble",
                    "-a", "28", "-j", "4", "-o", rebuilt, tree], check=True)
    subprocess.run([*baksmali, rebuilt, "-j", "4", "-o", verified], check=True)
    expected = {path.relative_to(tree) for path in tree.rglob("*.smali")}
    actual = {path.relative_to(verified) for path in verified.rglob("*.smali")}
    if expected != actual:
        raise ValueError(f"Class inventory changed in {jar_name}")
    for path in sorted(expected):
        # The assembler may omit explicit static zero initializers.
        old = DEFAULT_FIELDS.sub(r"\1", (tree / path).read_text())
        new = DEFAULT_FIELDS.sub(r"\1", (verified / path).read_text())
        # Address-based labels are renumbered when inserting instructions.
        if old != new and path.stem not in fixed | {"HwLightsService", "LightsService$LightImpl"}:
            raise ValueError(f"Unexpected assembly difference in {path}")
        if path.stem in fixed and ".catch Ljava/util/NoSuchElementException;" not in new:
            raise ValueError(f"Boot exception handler missing after assembly in {path}")
    target = (verified / LIGHTS / ("HwLightsService.smali" if jar_name == "services-magic.jar"
                                  else "LightsService$LightImpl.smali"))
    expected_guards = 1 if jar_name == "services-magic.jar" else 2
    if len(re.findall(r"if-nez v0, :cond_\w+\s+return p1", target.read_text())) < expected_guards:
        raise ValueError(f"Backlight guards missing from the assembled {jar_name}")
    data = rebuilt.read_bytes()
    if data[:8] != b"dex\n039\0":
        raise ValueError(f"Unexpected DEX version in {jar_name}")
    return data


def rebuild_jar(system, name, member, stage, classpath, boot_fixes):
    path = f"/system/framework/{name}"
    original = read_erofs(system, path)
    intermediate = stage / f"{name}.unaligned"
    aligned = stage / name
    with ZipFile(BytesIO(original)) as source, ZipFile(intermediate, "w") as jar:
        dex = source.read(member)
        if dex[:8] != b"dex\n039\0":
            raise ValueError(f"Unexpected input DEX version in {name}")
        patched = patch_dex(dex, name, stage, classpath, boot_fixes)
        for entry in source.infolist():
            jar.writestr(entry, patched if entry.filename == member else source.read(entry))
    zipalign = BUILD_DIR / "zipalign_jar.py"
    subprocess.run(["python3", zipalign, intermediate, aligned], check=True)
    subprocess.run(["python3", zipalign, "--check", aligned], check=True)
    with ZipFile(BytesIO(original)) as old, ZipFile(aligned) as new:
        if new.testzip() is not None or old.namelist() != new.namelist() or [
            entry for entry in old.namelist() if old.read(entry) != new.read(entry)
        ] != [member]:
            raise ValueError(f"Unexpected archive differences in {name}")
    return path, aligned.read_bytes()


def build(parts, stage, output, classpath):
    system = stage / "system_a.img"
    origin = parts / system.name
    subprocess.run(["cp", "--sparse=always", origin, system], check=True)
    props_path = "/system/build.prop"
    props = read_erofs(system, props_path)
    if f"ro.system.build.fingerprint={GSI_FINGERPRINT}".encode() not in props.splitlines():
        raise ValueError("Expected the PIPA MagicOS Android 16 donor")
    if props.count(b"ro.sf.lcd_density=280\n") != 1:
        raise ValueError("Unexpected donor density")
    prop_updates = {
        "msc.hiai.swing_gesture_ability": AIR_GESTURE_DISABLED,
        "ro.surface_flinger.use_content_detection_for_refresh_rate": "true",
        "ro.surface_flinger.set_idle_timer_ms": "1000",
    }
    if any(f"{key}=".encode() in props for key in prop_updates):
        raise ValueError("Unexpected existing donor settings")
    props = props.replace(b"ro.sf.lcd_density=280\n", b"ro.sf.lcd_density=400\n")
    props = props.rstrip(b"\n") + b"\n" + "".join(
        f"{key}={value}\n" for key, value in prop_updates.items()
    ).encode()

    # Keep the filesystem attributes of original executable JARs and build.prop.
    replacements = {props_path: props}
    boot_fixes = set()
    for name, member in (("services-magic.jar", "classes.dex"), ("services.jar", "classes2.dex")):
        path, data = rebuild_jar(system, name, member, stage, classpath, boot_fixes)
        replacements[path] = data
    if boot_fixes != {"HwAdbManager", *PRELOAD_WORKERS}:
        raise ValueError(f"Unexpected set of patched boot classes: {sorted(boot_fixes)}")
    with system.open("r+b") as raw:
        image = Image(raw)
        for path, data in replacements.items():
            inode = inode_at(image, path)
            if not stat.S_ISREG(inode.mode):
                raise ValueError(f"Expected a regular file at {path}")
            image.store_flat(inode, data)
        image.update_superblock()

    for path in NEW_FILES:
        if read_erofs(system, path, optional=True) is not None:
            raise ValueError(f"Unexpected existing donor file at {path}")
    delta = stage / "tuning.tar"
    metadata, apps = create_delta(system, delta)
    apply_layer(system, delta)
    with system.open("r+b") as raw:
        image = Image(raw)
        image.fix(incremental=True)
        for path, expected in metadata.items():
            if directory_metadata(image, path) != expected:
                raise ValueError(f"Directory metadata changed at {path}")
        if set(dict(image.children(inode_at(image, "/system/app")))) != apps - set(REMOVED_APPS):
            raise ValueError("The app inventory changed outside the two streaming packages")
    for path, expected in {**replacements, **NEW_FILES}.items():
        if read_erofs(system, path) != expected:
            raise ValueError(f"Incorrect contents at {path} in the final filesystem")
    subprocess.run([TOOLS / "fsck.erofs", "--extract", system], check=True)

    config = configparser.ConfigParser()
    config.read(BUILD_DIR / "config.ini")
    images = {"system": system, "product": build_panel_product(parts / "product_a.img", stage),
              "system_ext": parts / "system_ext_a.img"}
    images.update({name: REFERENCE / f"{name}_a.img" for name in ("vendor", "odm")})
    pack_super(config["super_partition"], images, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("partitions", type=Path, help="Directory containing the three donor slot-A images")
    parser.add_argument("--smali-classpath", required=True, help="Classpath containing smali and baksmali")
    parser.add_argument("--output", type=Path, default=BUILD_DIR / "super-magicos-pipa-tuned.img")
    args = parser.parse_args()
    output = args.output.absolute()
    if output.exists():
        parser.error(f"Output already exists: {output}")
    with TemporaryDirectory(prefix=".pipa-tuned-", dir=output.parent) as stage:
        build(args.partitions.absolute(), Path(stage), output, args.smali_classpath)


if __name__ == "__main__":
    main()
