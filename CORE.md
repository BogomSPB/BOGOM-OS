# BOGOM CORE 2.2.0-alpha.2 · neutral runtime

[Русский](CORE.ru.md) · [License](LICENSE) · [Tests](tests/test_neutral_boot.py)

CORE runs without a personal profile, SOUL or model weights. The bundled Text3D weights are for the desktop app. To run CORE and check the local service, use macOS or Linux with CPython 3.12 and its standard SQLite and zlib modules. No additional Python packages, account, API keys or network connection are required.

## Start

Download the [2.2.0-alpha.2 source ZIP](https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.2.0-alpha.2/BOGOM-OS-2.2.0-alpha.2.zip) and extract it into an empty directory. [Release notes and checksum](https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.2.0-alpha.2) · [Development branch](https://github.com/BogomSPB/BOGOM-OS/tree/main)

Open the `BOGOM-OS` folder containing `versions.json` in your terminal. Run `python3 -I -B tools/check.py`. Expect `BOGOM OS 2.2.0-alpha.2 OK 2`. [Report a run or an error](https://github.com/BogomSPB/BOGOM-OS/issues/1).

To inspect the status and restart in detail, run both commands from that same folder.

```sh
python3 -E -s -S -B BOGOM-CORE/v2/corectl.py status
python3 -E -s -S -B BOGOM-CORE/v2/local_core.py
```

The status JSON should show `core_release` as `2.2.0-alpha.2`, `mode` as `ready` and `identity` as `neutral`. The protocol version in `core_version` is 2. Vision, motion, local text and network sync are optional and can be unavailable.

The second command opens a temporary installation twice. Expect `new_boot` and `durable_receipt.replayed` to be true. The same request reads a saved receipt after the restart. The value of `personal_profile` stays `not_opened`. The demo removes its temporary files on normal exit.

## Memory and prediction

From the repository root, run these two focused checks for 2.2. Both run on the CPU with temporary data and no graphical desktop.

```sh
python3 -IB -m unittest discover -s tests -p test_semantic_memory.py
python3 -IB -m unittest discover -s tests -p test_inner_explanation.py
```

The [memory suite](tests/test_semantic_memory.py) links a new name to a 3D shape, reopens the journal and corrects the description. The [prediction suite](tests/test_inner_explanation.py) checks predictions about a choice recorded before the conditions change. Each successful suite ends with `OK`.

## Resuming a goal and checking earlier experience

Run these checks in the same folder with temporary data.

```sh
python3 -IB -m unittest discover -s tests -p test_inner_projects.py
python3 -IB -m unittest discover -s tests -p test_inner_experience.py
python3 -IB -m unittest discover -s tests -p test_rocket_stabilizers.py
```

The first suite checks what happens to a goal after an interruption or cancellation. The second asks whether the core can recover a solution after many unrelated events. The old record can suggest a step. Confirmation requires fresh evidence on the current virtual copy. The third suite checks the number and placement of rocket fins in [Text3D](BOGOM-INTELLIGENCE/TEXT3D.md).

When upgrading from 2.2.0-alpha.1, keep a backup of your journal and saved shapes. The CORE protocol remains at version 2. To see the new fin layout on an old rocket, generate a fresh model and save it under a different name.

## Upgrading from 2.1.0-alpha.3

Keep a copy of the old journal. When an earlier comparison lacks execution evidence, `history(series)[0]["legacy_choice"]` preserves the old answer. The current review returns `execution = missing` and defers the choice. An explicit [retest](BOGOM-INTELLIGENCE/comparison_cycle.py) creates a separate series. Confirmation covers the tested virtual contacts only.

## Verify the download

Download the named ZIP and `SHA256SUMS` from the release. Run `shasum -a 256 -c SHA256SUMS` in their directory. Compare the digest with the verified signed tag message. The checksum applies only to the named ZIP. GitHub generates its source snapshots separately.

## Compare three virtual samples

Run the [comparison](tools/compare_samples.py) twice from the root of the full source tree. The first run compares compression under load. The second compares sideways displacement for the same three samples. Both runs train on the CPU and start with an empty journal.

```sh
python3 -IB tools/compare_samples.py --count 3 --criterion compression
python3 -IB tools/compare_samples.py --count 3 --criterion shift
```

BOGOM INTELLIGENCE records its predictions before the simulated grippers measure the samples. The program checks that the journal can be reopened, removes the temporary data and prints a JSON report.

- `verified` means the predicted choice agrees with the checks. The `choice` index starts at zero.
- `defer` means the core withheld its choice. Read `reason` for the cause. The initial `proposal` can still be present.
- `hardware` and `command_ready` stay `false`. This exercise uses simulated contact only.

See the [recorded measurements](docs/lab/alpha3.json) for version 2.1.0-alpha.3. With the default seed, compression gave `choice = 2` (sample 3) and shift gave `choice = null` with `reason = uncertain`. Try `--count 2` for a pair. Run `python3 -IB tools/compare_samples.py --help` for all options.

## Test and rebuild

```sh
python3 -I -S -B -m unittest discover -s tests -p test_neutral_boot.py -v
python3 -E -s -S -B BOGOM-CORE/v2/build_neutral.py ../core-build
```

The four tests run a freshly built archive. They cover normal startup, a missing required capability, restart, receipt replay, two service launches on private pipes and denial of a personal session when its runtime is unavailable. No system service is installed.

Choose an unused path for `core-build`. The builder writes `source.zip`, `manifest.json` and `pin.txt`. The pin is the SHA-256 digest of the manifest. This standalone CORE archive has no separate signature. Keep the full source tree for the comparison and desktop examples.

The example does not upgrade an existing installation. Close the demo to stop it. Save any local edits separately. Return to an older version in its original directory. Optional functions such as encrypted calendar storage or release signature verification have additional dependencies. This kit does not verify physical devices, service registration at boot or long-term reliability.

### Project tests and desktop

Run the two test suites from the repository root. Local learning tests require a C++17 compiler. Install NumPy for the optional numeric checks in TOUCH.

```sh
python3 -I -B -m unittest discover -s tests
python3 -I -B -m unittest discover -s BOGOM-TOUCH
```

On macOS 14+ with Metal and Xcode Command Line Tools, build the desktop and run the checks in a temporary directory.

```sh
root="$PWD"
work=$(mktemp -d)
bash BOGOM-APP/presence-macos/build.sh "$work/BOGOM.app"
cd "$work"
python3 -I -B "$root/tools/macos/test_bundle.py" "$work/BOGOM.app"
python3 -I -B "$root/tools/macos/test_shapes.py" "$work/BOGOM.app"
```

Source license AGPL-3.0-only. Copyright © 2026 Andrey Kuznetsov (Bogom) and contributors.
