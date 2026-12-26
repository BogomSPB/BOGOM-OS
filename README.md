<a href="https://bogomspb.github.io/BOGOM-OS/">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/cover.png">
    <img width="100%" src="docs/assets/cover.gif" alt="BOGOM OS · A particle core, robot dog, manipulator and humanoid">
  </picture>
</a>

<p align="center"><a href="https://bogomspb.github.io/BOGOM-OS/">Explore in 3D</a>　 ·　 <a href="https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/BOGOM-OS-2.1.0-alpha.1.zip">Download alpha</a>　 ·　 <a href="CONTRIBUTING.md">Contribute</a>　 ·　 <a href="README.ru.md">Русский</a></p>

**BOGOM OS** is a local runtime for one core and multiple virtual bodies. When the body changes, the core checks which commands and sensors are available. Each body keeps its own experience on the device.

The developer alpha runs on macOS and Linux. The desktop requires macOS 14+ with Metal. The robots in the cover animation are visual concepts. Physical robot control is planned.

## Inside CORE

**[What CORE remembers](BOGOM-INTELLIGENCE/README.md)** · Explore the architecture, read a two-sign event and compare eight predictions across a restart.

**[Body handoff](https://bogomspb.github.io/BOGOM-OS/#experiment)** · An avatar completes two turns. After a switch to a simulated vacuum, CORE replies `denied` to the same command. When the avatar returns, CORE remembers the cup location supplied by the test and checks the camera again.

**[Motion calibration](https://bogomspb.github.io/BOGOM-OS/#motion)** · The controller estimates joint response and inertia for a prescribed trajectory. With feedback active in every trial, 480 training frames reduced mean endpoint error across the skeleton on a separate interval by a factor of 6.8 for the bird and 11.2 for the wolf. The chart shows the mean error after each training block.

[![Mean skeleton endpoint error at each training stage](docs/assets/motor-error.png)](https://bogomspb.github.io/BOGOM-OS/#motion)

The site replays recorded runs. To [reproduce them locally](tools/behavior), use the `main` branch. The alpha ZIP predates these scripts.

## Run the offline check

Unzip the release and open the `BOGOM-OS` directory. On macOS or Linux with CPython 3.12, run

```sh
python3 -I -B tools/check.py
```

Expected output is `BOGOM OS 2.1.0-alpha.1 OK 2`. The check restarts CORE, verifies a stored result and performs two steps in a virtual room. It uses temporary storage and requires no account or network access.

[CORE guide](CORE.md) · [Verify the archive](https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.1)

## The desktop as a virtual body

![Three Text3D point clouds showing a winged robot, a castle and a rocket](docs/assets/text3d.png)

These projections show actual Text3D output. MOTION controls joints for supported shapes. INTELLIGENCE measures prediction errors and saves experience locally. Custom assemblies use simplified movements.

[Five Text3D prompts and their part counts](BOGOM-INTELLIGENCE/TEXT3D.md)

[14 modules](versions.json) · [Desktop](BOGOM-APP/presence-macos) · [Text3D](BOGOM-INTELLIGENCE/gpu/text3d) · [BOGOM MOTION](BOGOM-MOTION) · [BOGOM INTELLIGENCE](BOGOM-INTELLIGENCE)

## Build and test

The [release README](https://github.com/BogomSPB/BOGOM-OS/blob/v2.1.0-alpha.1/README.md) includes the shell commands for both test suites and the desktop build. Local learning tests require C++17. The desktop requires macOS 14+, Metal and Xcode Command Line Tools.

## Verify the download

Download [SHA256SUMS](https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/SHA256SUMS) alongside the named ZIP and run `shasum -a 256 -c SHA256SUMS`. Compare the digest with the signed Git tag message. GitHub's automatic source archives use different packaging.

## Join us

Help by reporting a run, writing a test or improving the documentation. Russian and English are welcome.

[Try CORE on your machine](https://github.com/BogomSPB/BOGOM-OS/issues/1) · [Write a Text3D test](https://github.com/BogomSPB/BOGOM-OS/issues/2) · [Contribution guide](CONTRIBUTING.md)

---

**Andrey Kuznetsov (Bogom)**　·　[License](LICENSE)　·　[Report an issue](https://github.com/BogomSPB/BOGOM-OS/issues)

[Roadmap](ROADMAP.md) · [Discussions](https://github.com/BogomSPB/BOGOM-OS/discussions/18) · [CI](https://github.com/BogomSPB/BOGOM-OS/actions/workflows/check.yml) · [AGPL-3.0-only](LICENSE)
