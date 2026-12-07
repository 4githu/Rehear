#!/bin/zsh
set -euo pipefail

mode=${1:---mic}
if [[ $mode != --mic && $mode != --sample ]]; then
  print -u2 "Usage: $0 [--mic | --sample]"
  exit 2
fi

root=${0:A:h:h:h}
work=${REHEAR_EXPERIMENT_DIR:-/tmp/rehear-p2-p6-editor}
unity=${REHEAR_P1_UNITY_SOURCE:-/Users/user1/Rehear-unity}
copy=${REHEAR_P1_UNITY_COPY:-$work/Unity-p2-p6}
scratch="$work/source"
if [[ ${scratch:A} != /private/tmp/* || ${copy:A} != /private/tmp/* ||
      ${scratch:A} == ${unity:A} || ${copy:A} == ${unity:A} || ${copy:A} == ${scratch:A} ]]; then
  print -u2 "Choose distinct disposable Unity projects under /tmp."
  exit 2
fi
python=${REHEAR_P1_PYTHON:-/tmp/rehear-p1-backend/venv/bin/python}
p2="$root/experiments/p2-vad"
mkdir -p "$work"
if [[ ! -x "$python" ]]; then
  python="$work/venv/bin/python"
  if [[ ! -x "$python" ]]; then
    python3 -m venv "$work/venv"
    "$python" -m pip install -r "$root/backend/requirements-evc-dev.txt"
  fi
fi

model="$work/silero_vad.onnx"
aar="$work/onnxruntime-android-1.22.0.aar"
if [[ ! -f "$model" ]]; then
  url=$("$python" -c 'import json, sys; print(json.load(open(sys.argv[1]))["url"])' "$p2/model_pin.json")
  curl -fsSL "$url" -o "$model.part"
  mv "$model.part" "$model"
fi
if [[ ! -f "$aar" ]]; then
  curl -fsSL https://repo.maven.apache.org/maven2/com/microsoft/onnxruntime/onnxruntime-android/1.22.0/onnxruntime-android-1.22.0.aar -o "$aar.part"
  mv "$aar.part" "$aar"
fi

native=${REHEAR_EXPERIMENT_NATIVE:-$work/native}
if [[ ! -f "$native/librehear_vad.dylib" ]]; then
  "$python" -m pip install --target "$work/python-ort" -r "$p2/requirements.txt"
  "$python" "$p2/unity/build_native.py" --aar "$aar" --output "$native" \
      --macos-ort "$work/python-ort/onnxruntime/capi/libonnxruntime.1.32.0.dylib"
fi

export REHEAR_P1_PYTHON="$python"
if [[ ! -d "$scratch/Assets" ]]; then
  mkdir -p "$scratch"
  for directory in Assets Packages ProjectSettings; do
    /bin/cp -cR "$unity/$directory" "$scratch/"
  done
fi
install_experiments() {
  local scripts=Assets/02_Scripts
  local source_file
  for source_file in AudienceGazeController.cs LegacyAudienceEvcPlayer.cs PresentationController.cs \
    Evc/Audio/AudioSegmentCapture.cs Evc/Audience/AudienceAgent.cs \
    Evc/Audience/AudienceReactionCoordinator.cs Evc/Presentation/PresentationFlowController.cs \
    Evc/Contracts/EvcContracts.cs Evc/Transport/UnityWebRequestEvcApiClient.cs; do
    /bin/cp "$unity/$scripts/$source_file" "$1/$scripts/$source_file"
  done
  local patch_file
  for patch_file in "$root"/experiments/p2-p6/unity-{legacy-cleanup,avatar-playback}.patch; do
    if ! git -C "$1" apply --reverse --check "$patch_file" 2>/dev/null; then
      git -C "$1" apply "$patch_file"
    fi
  done
  "$python" "$p2/unity/install.py" "$1" --model "$model" --native "$native"
  "$python" "$root/experiments/p3-stream/unity/install.py" "$1"
  "$python" "$root/experiments/p5-p6/unity/install.py" "$1"
}
if [[ -f "$copy/ProjectSettings/ProjectVersion.txt" ]]; then
  if [[ -e "$copy/Temp/UnityLockfile" || -e "$copy/Assets/RehearDesktopTest.cs" ]]; then
    print -u2 "Close the experiment Editor first: $copy"
    exit 1
  fi
  install_experiments "$copy"
fi
install_experiments "$scratch"

export REHEAR_P1_UNITY_SOURCE="$scratch"
export REHEAR_P1_DESKTOP_DIR="$work"
export REHEAR_P1_COPY_REVISION="p2-p6"
export REHEAR_COACHING_RUBRIC=1
if [[ $mode == --mic ]]; then
  export EVC_AUDIO_STREAM_ENABLED=1 EVC_AUDIO_STREAM_EAGER=1 REHEAR_AUDIO_STREAM=1
  export EVC_SEMANTIC_REACTIONS=${REHEAR_SEMANTIC_REACTIONS:-0}
  export REHEAR_LOCAL_VAD=${REHEAR_LOCAL_VAD:-observe}
  exec "$root/experiments/p1-live/editor/desktop.command" --mic
fi
exec "$root/experiments/p1-live/editor/desktop.command"
