<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/core-transfer.png">
  <img src="docs/assets/core-transfer.gif" width="100%" alt="BOGOM OS concept. A particle core moves from a computer to a quadruped, a robot arm, a humanoid and a virtual avatar.">
</picture>

<h3 align="center">One core. Different bodies. On-device learning.</h3>

<p align="center"><em>Concept animation · physical robot integration is planned</em></p>

<p align="center">
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/BOGOM-OS-2.1.0-alpha.1.zip"><strong>Download ZIP</strong></a>　·
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.1">Release 2.1.0-alpha.1</a>　·
  <a href="README.md">Русский</a>　·
  <a href="CONTRIBUTING.md"><strong>Contribute</strong></a>　·
  <a href="LICENSE">AGPL-3.0-only</a>
</p>

**BOGOM OS** is an open platform for one local core to work across devices and virtual bodies. The core needs to track what it can sense, what it can control and how to verify the result each time it changes bodies.

> [!NOTE]
> **Developer alpha.** You can reproduce a virtual handoff and inspect host interfaces. Physical robot integration is planned. The source release requires an existing host OS.

## One task, different bodies

Imagine asking **“Find the cup and show me where it is.”** A virtual character could point to a table, a humanoid could coordinate gaze and gesture, a robot arm could position its gripper, and a quadruped could approach for a better view. These are design scenarios. Real-world cup search and hardware actuation are future work.

| Available now | What to inspect |
| --- | --- |
| [CORE](BOGOM-CORE/v2/body_diaries.py) | Which body observed an object, in which world and when |
| [ADAPT](BOGOM-CORE/v2/auto_adapt_boot.py) | Host interfaces and possible local connections |
| [CONNECTORS](BOGOM-CONNECTORS/virtual_room.py) | Confirmed turns and the stop on a change of virtual body |

## Try a body handoff

From the repository root with CPython 3.12 on macOS or Linux, run

```sh
python3 -B BOGOM-CORE/v2/body_adapt_demo.py
python3 -B BOGOM-CONNECTORS/virtual_room.py
```

The first simulation switches between a vacuum robot and a virtual avatar. A cup on the virtual desk stays associated with that world. Compare `return_before_read` and `return_after_read`. The avatar must verify the simulated camera again before `fixture_frame_verified` becomes true.

The second simulation confirms two turns, stops with `body_changed` and leaves one `right` command pending. Neither demonstration requires a physical robot.

## Join us

We welcome robotics and simulation engineers, testers, documentation writers and contributors working with Python, C++, Swift, Metal, accessibility or 3D geometry. You can start without writing code.

[Try CORE on your machine](https://github.com/BogomSPB/BOGOM-OS/issues/1) · [Write a Text3D test](https://github.com/BogomSPB/BOGOM-OS/issues/2) · [Contribution guide](CONTRIBUTING.md)

## Run the offline check

Unzip the release and open the `BOGOM-OS` directory. On macOS or Linux with CPython 3.12, run

```sh
python3 -I -B tools/check.py
```

Expected output is `BOGOM OS 2.1.0-alpha.1 OK 2`. The check restarts CORE, verifies a stored result and performs two steps in a virtual room. It uses temporary storage and requires no account or network access.

[CORE guide](CORE.md) · [Module inventory](versions.json) · [Desktop source](BOGOM-APP/presence-macos) · [Text3D](BOGOM-INTELLIGENCE/gpu/text3d)

## The desktop as a virtual body

![Three Text3D point clouds showing a winged robot, a castle and a rocket](docs/assets/text3d.png)

<p align="center"><em>Text3D output · 27, 9 and 12 parts · 65,536 particles per shape</em></p>

These projections show actual Text3D output. MOTION controls joints for supported shapes. INTELLIGENCE measures prediction errors and saves experience locally. Custom assemblies use simplified movements.

## Build and test

The [release README](https://github.com/BogomSPB/BOGOM-OS/blob/v2.1.0-alpha.1/README.md) includes the shell commands for both test suites and the desktop build. Local learning tests require C++17. The desktop requires macOS 14+, Metal and Xcode Command Line Tools.

Text3D uses a limited vocabulary. Try `Стань птицей` to switch to a bird and `Вернись` to return to the particle cloud. Free-form voice conversations, physical actuator control and network sync are outside this release.

## Verify the download

Download [SHA256SUMS](https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/SHA256SUMS) alongside the named ZIP and run `shasum -a 256 -c SHA256SUMS`. Compare the digest with the signed Git tag message. GitHub's automatic source archives use different packaging.

---

**Andrey Kuznetsov (Bogom)**　·　[License](LICENSE)　·　[Report an issue](https://github.com/BogomSPB/BOGOM-OS/issues)
