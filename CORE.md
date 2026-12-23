# BOGOM CORE 2.1.0-alpha.1 · neutral runtime

[Русский](CORE.ru.md) · [License](LICENSE) · [Tests](tests/test_neutral_boot.py)

CORE runs independently. CORE needs no profile, SOUL or model weights. Text3D weights are bundled for the desktop. On macOS or Linux, startup and the local service exercise need CPython 3.12 with the standard SQLite and zlib modules. No pip packages, account, keys or network are needed.

## Start

Extract the ZIP into an empty directory. From the directory containing this file, run

```sh
python3 -E -s -S -B BOGOM-CORE/v2/corectl.py status
python3 -E -s -S -B BOGOM-CORE/v2/local_core.py
```

The status JSON should show `core_release` as `2.1.0-alpha.1`, `mode` as `ready` and `identity` as `neutral`. The protocol version in `core_version` is 2. Vision, motion, local text and network sync are optional and can be unavailable.

The second command opens a temporary installation twice. Expect `new_boot` and `durable_receipt.replayed` to be true. The same request reads a saved receipt after the restart. The value of `personal_profile` stays `not_opened`. The demo removes its temporary files on normal exit.

## Test and rebuild

```sh
python3 -I -S -B -m unittest discover -s tests -p test_neutral_boot.py -v
python3 -E -s -S -B BOGOM-CORE/v2/build_neutral.py ../core-build
```

The four tests run a freshly built archive. They cover normal startup, a missing required capability, restart, receipt replay, two service launches on private pipes and denial of a personal session when its runtime is unavailable. No system service is installed.

Choose an unused path for core-build. The builder writes a 47-file source.zip, manifest.json and pin.txt with the manifest SHA-256. The original build reproduced on macOS and Linux ARM64. Compare checksums with an independently trusted copy. The standalone core archive has no separate signature.

The example does not upgrade an existing installation. Close the demo to stop it. Save any local edits separately. Return to an older version in its original directory. Optional functions such as encrypted calendar storage or release signature verification have additional dependencies. This kit does not verify physical devices, service registration at boot or long-term reliability.

Source license AGPL-3.0-only. Copyright © 2026 Andrey Kuznetsov (Bogom) and contributors.
