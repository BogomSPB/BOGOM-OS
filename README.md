[![BOGOM OS • One core. Many bodies.](docs/assets/cover.png)](https://bogomspb.github.io/BOGOM-OS/)

<p align="center"><a href="https://bogomspb.github.io/BOGOM-OS/"><strong>Explore the 3D demo</strong></a>　·　<a href="https://github.com/BogomSPB/BOGOM-OS/discussions/18">Discussions</a>　·　<a href="ROADMAP.md">Roadmap</a></p>

<p align="center">
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/BOGOM-OS-2.1.0-alpha.1.zip"><strong>Download ZIP</strong></a>　·
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.1">Release 2.1.0-alpha.1</a>　·
  <a href="README.ru.md">Русский</a>　·
  <a href="CONTRIBUTING.md"><strong>Contribute</strong></a>　·
  <a href="LICENSE">AGPL-3.0-only</a>
</p>

[![CORE tests](https://github.com/BogomSPB/BOGOM-OS/actions/workflows/check.yml/badge.svg)](https://github.com/BogomSPB/BOGOM-OS/actions/workflows/check.yml) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

**BOGOM OS** is an open platform for one local core to work across devices and virtual bodies. The core needs to track what it can sense, what it can control and how to verify the result each time it changes bodies.

> [!NOTE]
> **Developer alpha.** You can reproduce a virtual handoff and inspect host interfaces. Physical robot integration is planned. The source release requires an existing host OS.

## Inside CORE

[Step through nine commands](https://bogomspb.github.io/BOGOM-OS/#experiment) · [Inspect motor learning](https://bogomspb.github.io/BOGOM-OS/#motion) · [Run locally](tools/behavior)

**What survives a body change?** An avatar completes three turns. Switch bodies after two and the connector stops. In a separate run we send that third turn directly through the fixture interface. CORE replies `denied`. On return, the avatar retains its desk memory and needs a fresh frame to verify the camera.

**How does the controller adapt?** The motor estimates joint response and inertia for a prescribed motion. After 480 training frames, mean endpoint error on a separate segment fell by a factor of 23.9 for the bird and 67.7 for the wolf. The bird's coefficients were recovered after reopening the database. The plot shows individual segments, while the means cover the entire skeleton. These are simulation results only.

[![Wing and leg endpoint errors before and after calibration](docs/assets/motor-error.png)](https://bogomspb.github.io/BOGOM-OS/#motion)

We build our own models. A separate [local prediction experiment](tools/learning_demo.py) uses a C++17 library and a repeating signal to check that experience survives a restart.

## Run the offline check

Unzip the release and open the `BOGOM-OS` directory. On macOS or Linux with CPython 3.12, run

```sh
python3 -I -B tools/check.py
```

Expected output is `BOGOM OS 2.1.0-alpha.1 OK 2`. The check restarts CORE, verifies a stored result and performs two steps in a virtual room. It uses temporary storage and requires no account or network access.

[CORE guide](CORE.md) · [Module inventory](versions.json) · [Desktop source](BOGOM-APP/presence-macos) · [Text3D](BOGOM-INTELLIGENCE/gpu/text3d)

<p align="center">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/poster.png">
  <img src="docs/assets/transfer.gif" width="640" alt="BOGOM OS concept. A particle core moves from a computer to a quadruped, a robot arm, a humanoid and a virtual avatar.">
</picture>
</p>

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

## The desktop as a virtual body

![Three Text3D point clouds showing a winged robot, a castle and a rocket](docs/assets/text3d.png)


These projections show actual Text3D output. MOTION controls joints for supported shapes. INTELLIGENCE measures prediction errors and saves experience locally. Custom assemblies use simplified movements.

## What you can verify

| Capability | Status | Evidence |
|---|---|---|
| Offline, profile-free startup | Available | [Boot and restart](tools/check.py) |
| Body change | Simulation | [Two turns and a stop](BOGOM-CONNECTORS/virtual_room.py) |
| Learning and restore | Synthetic input | [C++17 example](tools/learning_demo.py) |
| macOS desktop | Build from source | [Build script](BOGOM-APP/presence-macos/build.sh) |
| Shape generation | Limited vocabulary | [Text3D](BOGOM-INTELLIGENCE/gpu/text3d) |
| Physical actuation, free dialogue, USB boot | Planned | [Milestones](ROADMAP.md) |

The diagram groups modules by role. The dashed line marks future integration.

```mermaid
flowchart TD
    C[BOGOM CORE] --> D[ADAPT]
    C --> I[INTELLIGENCE]
    C --> M[MEMORY]
    D --> V[CONNECTORS]
    V --> R[Virtual room]
    V -.-> H[Physical devices]
    I --> A[APP + MOTION]
    A --> B[Virtual body]
    style C fill:#ceff49,color:#101314,stroke:#101314
    click C "https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-CORE"
    click D "https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-ADAPT"
    click I "https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-INTELLIGENCE"
    click M "https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-MEMORY"
    click V "https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-CONNECTORS"
```

[CORE](BOGOM-CORE) · [ADAPT](BOGOM-ADAPT) · [INTELLIGENCE](BOGOM-INTELLIGENCE) · [MEMORY](BOGOM-MEMORY) · [CONNECTORS](BOGOM-CONNECTORS)

## Build and test

The [release README](https://github.com/BogomSPB/BOGOM-OS/blob/v2.1.0-alpha.1/README.md) includes the shell commands for both test suites and the desktop build. Local learning tests require C++17. The desktop requires macOS 14+, Metal and Xcode Command Line Tools.

Text3D uses a limited vocabulary. Try `Стань птицей` to switch to a bird and `Вернись` to return to the particle cloud. Free-form voice conversations, physical actuator control and network sync are outside this release.

## Verify the download

Download [SHA256SUMS](https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/SHA256SUMS) alongside the named ZIP and run `shasum -a 256 -c SHA256SUMS`. Compare the digest with the signed Git tag message. GitHub's automatic source archives use different packaging.

---

**Andrey Kuznetsov (Bogom)**　·　[License](LICENSE)　·　[Report an issue](https://github.com/BogomSPB/BOGOM-OS/issues)


[14 modules](versions.json) · [Video](https://bogomspb.github.io/BOGOM-OS/assets/bodies.mp4) · [Simulation](https://github.com/BogomSPB/BOGOM-OS/labels/simulation) · [Hardware](https://github.com/BogomSPB/BOGOM-OS/issues/14)
