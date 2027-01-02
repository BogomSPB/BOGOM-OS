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
cp "$tree/BOGOM-CORE/v2/"{particle_body,motion_policy,appearance,core_version,desktop_dialogue,form_reasoning,desktop_presence,presence_budget}.py "$resources/src/BOGOM-CORE/v2/"
intel="$tree/BOGOM-INTELLIGENCE"
mkdir -p "$contents/Frameworks"
bash "$intel/build.sh" "$contents/Frameworks/intelligence.dylib"
codesign --force --sign - "$contents/Frameworks/intelligence.dylib"
mkdir -p "$contents/Helpers"
cell="$intel/../BOGOM-ADAPT/cell"
c++ -std=c++17 -O3 "$cell/worker.cpp" -o "$contents/Helpers/cell-worker"
codesign --force --sign - "$contents/Helpers/cell-worker"
cp "$cell/"{learner,feed}.py "$resources/src/BOGOM-CORE/v2/"
cp "$intel/"{intelligence,prior,external,body_language,object_learning,object_experience,object_profiles,physical_prediction,causal_study,experiment_memory,experiment_fixture,experiment_dialogue,contact_transfer,contact_coverage,physical_concepts,concept_memory,concept_dialogue,body_discovery,body_memory,body_fixture,body_dialogue,load_evidence,response_law,world_model,world_session,world_fixture,world_intervention,world_influence,motion_review,world_memory,world_reference,world_return,world_dialogue,desktop_prediction,plan_evidence,mental_trials,deliberation,risk_fixture,thought_dialogue,knowledge_search,contact_inquiry,inquiry_fixture,inquiry_memory,inquiry_dialogue,curriculum,learning_bench,curriculum_memory,learning_goals,skill_composition,skill_bench,long_term,horizon_dialogue,skill_synthesis,skill_exam,skill_library,created_dialogue,portable_policy,transfer_library,transfer_bench,transfer_dialogue,sensor_trust,sensor_session,sensor_bench,probe_search,probe_session,probe_bench,freshness,fresh_bench,knowledge_revision,revision_bench,reasoning_search,reasoning_bench,reasoning_memory,comparison_language,comparison_dialogue,comparison_bench,execution_trace,execution_memory,contact_contrast,independent_probe,surface_trace,terminal_fixture,probe_ledger,comparison_cycle,semantic_memory,semantic_grounding,semantic_dialogue,shape_trials,affordances,affordance_dialogue,facet_programs,facet_memory,facet_dialogue,shape_causes,cause_memory,cause_dialogue,analogy_rules,analogy_memory,analogy_dialogue,abstraction_rules,abstraction_memory,abstraction_dialogue,concept_search,concept_learning,concept_gap_dialogue,state_search,state_ranges,state_dialogue,information_search,information_memory,information_tasks,information_dialogue,hypothesis_memory,hypothesis_search,hypothesis_shape,inner_model,inner_goals,inner_route,inner_joint,inner_task,inner_composition,inner_skills,inner_strategy,inner_practice,inner_study,inner_future,inner_foresight,inner_initiative,inner_delivery,inner_investment,inner_difficulty,inner_projects,inner_history,inner_retention,inner_experience,inner_detour,inner_recovery,inner_method,inner_learning,inner_outlook,inner_reconsider,inner_topic,inner_resource,inner_value,inner_scene,inner_pause,inner_schedule,inner_progress,inner_return,inner_inquiry,inner_priority,inner_criterion,inner_reason,inner_request,inner_explanation,inner_subgoal,inner_checkpoint,inner_memory,inner_shape,inner_dialogue,hypothesis_origin,hypothesis_dialogue}.py "$resources/src/BOGOM-CORE/v2/"
cp "$tree/BOGOM-MEMORY/v2/object_memory.py" "$tree/BOGOM-CORE/v2/object_handling.py" "$resources/src/BOGOM-CORE/v2/"
cp "$intel/gpu/text3d/"{vocabulary.py,decoder.py,recipes.py,robot_shapes.py,text3d.py,solids.py,text3d.bin,profiles.json} "$resources/src/BOGOM-CORE/v2/"
helper="$contents/Helpers/BOGOMDesktop.app"
mkdir -p "$helper/Contents/MacOS"
cp "$contents/MacOS/Presence" "$helper/Contents/MacOS/BOGOMDesktop"
/usr/bin/python3 - "$contents/Info.plist" "$helper/Contents/Info.plist" <<'PY'
import plistlib,sys
with open(sys.argv[1],"xb") as f:
    plistlib.dump({"CFBundleIdentifier":"ru.bogom.presence","CFBundleName":"Образ BOGOM",
      "CFBundleDisplayName":"Образ BOGOM","CFBundleExecutable":"Presence","CFBundlePackageType":"APPL",
      "CFBundleShortVersionString":"2.2.0","CFBundleVersion":"38","BOGOMRelease":"2.2.0-alpha.2",
      "LSMinimumSystemVersion":"14.0","NSHighResolutionCapable":True},f)
with open(sys.argv[2],"xb") as f:
    plistlib.dump({"CFBundleIdentifier":"ru.bogom.presence.desktop","CFBundleName":"BOGOM Desktop",
      "CFBundleExecutable":"BOGOMDesktop","CFBundlePackageType":"APPL","LSUIElement":True,
      "CFBundleShortVersionString":"2.2.0","CFBundleVersion":"38","BOGOMRelease":"2.2.0-alpha.2",
      "LSMinimumSystemVersion":"14.0","NSHighResolutionCapable":True},f)
PY
codesign --force --sign - "$helper"
codesign --force --sign - "$scratch/Presence.app"
mv "$scratch/Presence.app" "$target"
