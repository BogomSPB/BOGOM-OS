<p align="center">
  <img src="docs/assets/bogom-os.svg" width="100%" alt="BOGOM OS — one core connected to several devices">
</p>

<h3 align="center">One core. Different bodies. On-device learning.</h3>

<p align="center">
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/BOGOM-OS-2.1.0-alpha.1.zip"><strong>Download ZIP</strong></a>　·
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.1">Release 2.1.0-alpha.1</a>　·
  <a href="README.md">Русский</a>　·
  <a href="CONTRIBUTING.md"><strong>Contribute</strong></a>　·
  <a href="LICENSE">AGPL-3.0-only</a>
</p>

**BOGOM OS** combines a local runtime, virtual bodies and a particle desktop for macOS. The desktop can assemble shapes from Russian text commands and track how well it predicts changes in body size and movement.

> [!NOTE]
> **Developer alpha.** The source archive includes Text3D weights. An existing host OS is required. There is no bootable image yet.

![Three Text3D point clouds showing a winged robot, a castle and a rocket](docs/assets/text3d.png)

<p align="center"><em>Text3D output · 27, 9 and 12 parts · 65,536 particles per shape</em></p>

## Why BOGOM OS?

What can a creature keep from learning to fly when it switches to a body with legs? Our goal is to preserve useful experience across bodies. The desktop lets us test individual steps today. General skill transfer remains an open problem.

**Build.** Text3D turns familiar words and spatial relations into a mesh. The illustration shows projections of the actual particle clouds sampled from those meshes.

**Move.** MOTION controls virtual joints for supported bodies. Custom assemblies use simplified movements.

**Learn.** INTELLIGENCE predicts changes before observing the next frame and saves local experience separately from the supplied model weights.

## Join us

We welcome testers, documentation writers and contributors working with Python, C++, Swift, Metal, accessibility or 3D geometry. You can start without writing code.

[Try CORE on your machine](https://github.com/BogomSPB/BOGOM-OS/issues/1) · [Write a Text3D test](https://github.com/BogomSPB/BOGOM-OS/issues/2) · [Contribution guide](CONTRIBUTING.md)

## Run the offline check

Unzip the release and open the `BOGOM-OS` directory. On macOS or Linux with CPython 3.12, run

```sh
python3 -I -B tools/check.py
```

Expected output is `BOGOM OS 2.1.0-alpha.1 OK 2`. The check restarts CORE, verifies a stored result and performs two steps in a virtual room. It uses temporary storage and requires no account or network access.

[CORE guide](CORE.md) · [Module inventory](versions.json) · [Desktop source](BOGOM-APP/presence-macos) · [Text3D](BOGOM-INTELLIGENCE/gpu/text3d)

## Build and test

The [release README](https://github.com/BogomSPB/BOGOM-OS/blob/v2.1.0-alpha.1/README.md) includes the shell commands for both test suites and the desktop build. Local learning tests require C++17. The desktop requires macOS 14+, Metal and Xcode Command Line Tools.

Text3D uses a limited vocabulary. Try `Стань птицей` to switch to a bird and `Вернись` to return to the particle cloud. Free-form voice conversations, physical actuator control and network sync are outside this release.

## Verify the download

Download [SHA256SUMS](https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/SHA256SUMS) alongside the named ZIP and run `shasum -a 256 -c SHA256SUMS`. Compare the digest with the signed Git tag message. GitHub's automatic source archives use different packaging.

---

**Andrey Kuznetsov (Bogom)**　·　[License](LICENSE)　·　[Report an issue](https://github.com/BogomSPB/BOGOM-OS/issues)
