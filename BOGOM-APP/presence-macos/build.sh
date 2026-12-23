#!/bin/bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
tree=$(cd "$here/../.." && pwd)
target=${1:?Укажите путь для нового приложения .app}
if [[ -e "$target" || -L "$target" ]]; then
    echo "Для сборки нужен новый путь .app" >&2
    exit 2
fi
scratch=$(mktemp -d "$(dirname "$target")/.presence-build.XXXXXXXX")
trap 'rm -rf "$scratch"' EXIT
contents="$scratch/Presence.app/Contents"
resources="$contents/Resources"
mkdir -p "$contents/MacOS" "$resources/src/BOGOM-APP/presence-macos" "$resources/src/BOGOM-CORE/v2"
xcrun swiftc -D "${DESK_MODE:-RELEASE}" -swift-version 5 -O "$tree/BOGOM-MOTION/VirtualMotor.swift" "$here/Skeleton.swift" "$here/Motion.swift" "$here/Interaction.swift" "$here/CustomDust.swift" "$here/TextShape.swift" "$here/RenderResources.swift" "$here/Renderer.swift" "$here/SurfaceController.swift" "$here/BatchBudget.swift" \
    "$here/DesktopArtwork.swift" "$here/DesktopWallpaper.swift" "$here/DesktopHost.swift" "$here/DesktopChat.swift" "$here/main.swift" \
    -framework AppKit -framework Metal -framework MetalKit -o "$contents/MacOS/Presence"
mkdir -p "$resources/src/BOGOM-MOTION"
cp "$tree/BOGOM-MOTION/"{desktop_motor,body_skills}.py "$resources/src/BOGOM-MOTION/"
/usr/bin/python3 -IB "$here/geometry.py" "$resources"
cp "$here/Presence.metal" "$resources/"
cp "$tree/BOGOM-CORE/v2/"{particle_body,motion_policy,appearance,core_version,desktop_dialogue,desktop_presence,presence_budget}.py "$resources/src/BOGOM-CORE/v2/"
intel="$tree/BOGOM-INTELLIGENCE"
mkdir -p "$contents/Frameworks"
bash "$intel/build.sh" "$contents/Frameworks/intelligence.dylib"
codesign --force --sign - "$contents/Frameworks/intelligence.dylib"
mkdir -p "$contents/Helpers"
cell="$intel/../BOGOM-ADAPT/cell"
c++ -std=c++17 -O3 "$cell/worker.cpp" -o "$contents/Helpers/cell-worker"
codesign --force --sign - "$contents/Helpers/cell-worker"
cp "$cell/"{learner,feed}.py "$resources/src/BOGOM-CORE/v2/"
cp "$intel/"{intelligence,prior,external,body_language}.py "$resources/src/BOGOM-CORE/v2/"
cp "$intel/gpu/text3d/"{vocabulary.py,decoder.py,recipes.py,text3d.py,solids.py,text3d.bin,profiles.json} "$resources/src/BOGOM-CORE/v2/"
helper="$contents/Helpers/BOGOMDesktop.app"
mkdir -p "$helper/Contents/MacOS"
cp "$contents/MacOS/Presence" "$helper/Contents/MacOS/BOGOMDesktop"
/usr/bin/python3 - "$contents/Info.plist" "$helper/Contents/Info.plist" <<'PY'
import plistlib,sys
with open(sys.argv[1],"xb") as f:
    plistlib.dump({"CFBundleIdentifier":"ru.bogom.presence","CFBundleName":"Образ Богома",
      "CFBundleDisplayName":"Образ Богома","CFBundleExecutable":"Presence","CFBundlePackageType":"APPL",
      "CFBundleShortVersionString":"2.1.0","CFBundleVersion":"1","BOGOMRelease":"2.1.0-alpha.1",
      "LSMinimumSystemVersion":"14.0","NSHighResolutionCapable":True},f)
with open(sys.argv[2],"xb") as f:
    plistlib.dump({"CFBundleIdentifier":"ru.bogom.presence.desktop","CFBundleName":"BOGOM Desktop",
      "CFBundleExecutable":"BOGOMDesktop","CFBundlePackageType":"APPL","LSUIElement":True,
      "CFBundleShortVersionString":"2.1.0","CFBundleVersion":"1","BOGOMRelease":"2.1.0-alpha.1",
      "LSMinimumSystemVersion":"14.0","NSHighResolutionCapable":True},f)
PY
codesign --force --sign - "$helper"
codesign --force --sign - "$scratch/Presence.app"
mv "$scratch/Presence.app" "$target"
