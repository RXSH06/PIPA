# PIPA ROM ports

Firmware porting and packaging workflows for the Xiaomi Pad 6 (`pipa`). Each port uses its own donor for Android userspace and a matching Pad 6 hardware stack.

| ROM | Donor | Guide |
| --- | --- | --- |
| HyperOS / RXSH OS | Xiaomi Pad 6S Pro China (`sheng`), HyperOS 3 `OS3.0.306.0.WNXCNXM` | [Build, downloads, and flashing](HyperOS/README.md) |
| MagicOS | Honor NDL-W09 MysticGSI, Android 16 | [Build, downloads, and flashing](MagicOS/README.md) |

The workflows assemble filesystem images from existing firmware. Each ROM directory contains its own device configuration, build tools integration, patches, and documentation. Build outputs and local firmware inputs stay with the respective workflow.

Neither ROM has a verified public binary download at present. See each guide for output locations and verification status.

The public source layout keeps generated images, raw diagnostics, signing keys, and staged firmware out of Git. Obtain the exact donor and Pad 6 firmware inputs from sources you are authorized to use. Each guide describes its local dependencies and identifies what needs to be staged before building.
