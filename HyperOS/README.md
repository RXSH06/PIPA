# HyperOS 3 / RXSH OS for Xiaomi Pad 6

This port uses Xiaomi Pad 6S Pro China (`sheng`) HyperOS 3 `OS3.0.306.0.WNXCNXM` as the Android userspace donor. The Xiaomi Pad 6 (`pipa`) boot chain, vendor, and ODM supply the hardware stack. The target profile is 2880 × 1800 at 340 dpi, with up to 144 Hz where the panel and runtime refresh policy support it.

## Requirements and inputs

- Linux, Bash, Python 3.12 or newer, free space for both archives, raw super images, extracted trees, and a complete output.
- EROFS tools with extraction, compressed repacking, and file-context support. Stage executable `dump.erofs`, `fsck.erofs`, and `mkfs.erofs` under `HyperOS/tools/` or set `PIPA_TOOLS_DIR`.
- Stage compatible Android `lpmake`, `lpunpack`, and `simg2img` in the same directory. Install Fastboot and ADB for device work. OTA payloads require `payload-dumper-go` or `payload_dumper`.
- One matching PIPA base archive or separately supplied matching PIPA firmware in `extracted_base/`. For the super build, the builder can use `reference_iqra/unpacked_super/{vendor,odm}_a.img` if direct PIPA images are absent.
- One Sheng donor archive in `input_port/`. The [input download script](download_roms.sh) records the PIPA and Sheng fastboot archive URLs. Verify the input release before use.
- The `patches/` directory contains RXSH device patches. The tracked feature XML is applied automatically. App replacement stages look for their specific payloads under that tree, including `MiuiCamera`, `Settings`, `Provision`, and optional Google packages. Supply the matching payloads locally if you need the historical app profile. The optional curated `rxsh_os_build/product/` takes precedence over the Sheng product image. For a matching SELinux contexts file, use `rxsh_os_build/combined_file_contexts`.

## Build

Run the numbered pipeline from `HyperOS/`.

```bash
bash ./00_setup_env.sh
# Copy the matching archives into input_base/ and input_port/.
python3 01_extract_roms.py
python3 02_patch_rom.py
python3 03_build_super.py
python3 04_generate_flash_kit.py
sha256sum output/super.img
```

The extractor handles directly packaged images, OTA payloads if a dumper is installed, and a single raw or sparse `super.img`. For segmented super images, use the release's format-appropriate extractor first and stage the resulting raw partition images. The donor's versions are checked by the patch stage. Use fresh extraction and working directories for a changed input set.

## Downloads

A public download for this port has not been verified. The build produces `output/super.img`; the flash-kit step generates the platform scripts and stages available PIPA boot-side images. Stock and donor download URLs in the input script point to build inputs.

## Installation

1. Back up userdata, verify that the bootloader is unlocked, and keep a compatible Pad 6 rollback image available.
2. Enter bootloader Fastboot and run `fastboot getvar product`. Proceed only if the device reports `pipa`. Confirm the matching boot, vendor_boot, dtbo, and vbmeta images before using a fresh-install kit.
3. Inspect the generated `output/flash_all.sh` or `output/flash_all.bat` and the staged image set. The full kit formats userdata and erases metadata. Run it from a host with the suitable Fastboot binaries.
4. Check boot completion, Settings, Wi-Fi, camera, touch, stylus, and panel modes. Capture boot errors with `bash ./05_debug_boot.sh` if needed.

## Fixes and known limitations

The patch stage applies target display feature XML, locale and branding defaults, selected China-package and telemetry removal, Google service properties, and RXSH performance properties. It uses the staged matching app replacements when supplied.

Actual frame rates, touch and pen behavior, app integrity, and Google features depend on the exact build inputs and runtime stack. A fresh combination needs device verification. The older HyperOS 4 notes describe a different donor; the current pipeline targets Sheng HyperOS 3.

The [RXSH Animations add-on](patches/RXSHAnimations) includes its Java and resource sources. Build it separately with `LOS=/path/to/lineage bash patches/RXSHAnimations/build.sh` and the SDK prebuilts, Java, and ZIP tools listed in that script.
