# MagicOS 10 for Xiaomi Pad 6

This experimental port combines the Honor NDL-W09 MysticGSI Android 16 donor with Xiaomi Pad 6 (`pipa`) vendor, ODM, and a matching working Pad 6 boot chain. The recorded UI build identified itself as `NDL-LGRP11-CHN 10.0.0.113(SP7)`.

## Requirements and inputs

| Input | Required value or source |
| --- | --- |
| Host | Linux, Python 3.12 or newer, Java, GNU `patch`, `secilc`, `debugfs` from e2fsprogs, and Android build-tools (`aapt2`, `apksigner`) |
| Image utilities | `MagicOS/tools/` or `PIPA_TOOLS_DIR` containing `simg2img`, `lpunpack`, `lpmake`, and compatible `mkfs.erofs`, `dump.erofs`, `fsck.erofs` with TAR layer and EROFS metadata support |
| Donor archive | `Magicos-NDL-W09-16-eng.root-AB-20251214-MysticGSI.zip`, containing raw ext4 system with the expected fingerprint checked by the builder |
| PIPA hardware images | `vendor_a.img` and `odm_a.img` under `MagicOS/inputs/hardware/` or `PIPA_HARDWARE_DIR`, from the verified PIPA reference. The recorded vendor incremental was `OS2.0.13.0.UMZCNXM`. |
| Framework tools | Smali and Baksmali classpath (including dependencies), matching MagicOS `framework-res.apk`, and apksigner classpath |
| Overlay signing | Local PKCS#8 signing key and matching certificate for the display overlays |
| Camera and QCC | Xiaomi `libcamera_algoup_jni.xiaomi.so` and matching camera APK, verified by the hashes in [the camera builder](build_pipa_camera.py), plus the matching HyperOS `system_ext.img` for QCC binary comparison. A HyperOS port build is unnecessary for this input. |
| Google | The pinned `MindTheGapps-16.0.0-arm64-20261023_034858.zip` and `gms-policy-helper.jar` from the RN10 Pro MagicOS Google Services archive. See the pinned hashes in [the GApps builder](build_pipa_google.py) and [the network builder](build_pipa_google_network.py). |

Keep private signing material and licensed donor, camera, and Google inputs outside source control. Use a scratch disk with space for the raw donor, extracted partitions, disassembled DEX, and sparse output. The final output parent must exist.

## Build

Run from the repository root. Set the environment paths in this example to your staged inputs.

```bash
mkdir -p magicos-output
python3 MagicOS/build_pipa_release.py \
  --archive "$MAGICOS_DONOR" --scratch "$MAGICOS_SCRATCH" \
  --smali-classpath "$SMALI_CLASSPATH" \
  --camera-jni "$XIAOMI_CAMERA_JNI" --camera-apk "$XIAOMI_CAMERA_APK" \
  --framework "$MAGICOS_FRAMEWORK_RES" --apksigner-classpath "$APKSIGNER_CLASSPATH" \
  --key "$OVERLAY_KEY" --cert "$OVERLAY_CERT" \
  --hyperos-system-ext "$HYPEROS_SYSTEM_EXT" \
  --gapps "$GAPPS_ARCHIVE" --network-helper "$GMS_POLICY_HELPER" \
  --output magicos-output/super-magicos-pipa-google-network.img
sha256sum magicos-output/super-magicos-pipa-google-network.img
```

Supply `--aapt2` or `--secilc` if they are outside PATH. The release builder calls the individual builders in order and stops on a failed check. Use each `build_pipa_*.py --help` to rebuild from an unpacked, known-good intermediate.

## Downloads

A public download for this port has not been verified. The previously device-tested Google-enabled image was `super-magicos-pipa-google.img` (SHA-256 `b830de2bca2ca3bdd6a99034d464cdc6f58df35bc66e2e461c2b1313d6ea2530`). The separately host-verified Google network candidate was `super-magicos-pipa-google-network.img` (SHA-256 `c0dae7a0bf4c1196582fc71693e618e0ae7081a45c8ee00f52c0858ba74b814d`). A new build can have a different hash.

## Installation

1. Back up userdata and keep the previous working PIPA images available for rollback. Verify the unlocked device reports `pipa` with `fastboot getvar product` and confirm its slot and super layout.
2. The build output is a slot-A super image. On an existing compatible PIPA boot chain, use the verified Fastboot mode for physical super, then flash only the intended image using `fastboot flash super /path/to/verified-super.img`. Reboot after Fastboot reports success.
3. A fresh base install requires a separately verified PIPA boot stack and an installation plan for its encryption and userdata state. Keep the PIPA firmware matched and preserve a rollback path before changing boot or userdata.
4. After boot, verify `sys.boot_completed`, actual device identity, display and media volume, camera, Wi-Fi, and Google sign-in after a restart.

## Implemented fixes and known limitations

- Mount layout and preserved PIPA hardware images, legacy EROFS symlink repair, and SELinux policy compatibility checks.
- Narrow factory HAL and preload worker exception handling integrated with the Smali tuning stage.
- Backlight adaptation, 350 dpi display profile, control-center and display-size overlays, and refresh policy.
- HyperOS camera and JNI compatibility, PIPA QCC activation, selected Honor app removal, and adjusted media volume steps.
- Android 16 ARM64 Google app integration and a scoped Google per-app network policy repair.

The newly assembled release driver needs an end-to-end image build and a device boot test. The earlier network candidate was host-verified, with the live rule tested separately. A successful host SELinux check does not establish runtime enforcing behavior. A different saved media scale can require adjusting volume after installation.
