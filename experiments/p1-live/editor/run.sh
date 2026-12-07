#!/bin/zsh
set -euo pipefail

if [[ $# != 4 ]]; then
    echo "Usage: $0 UNITY_SOURCE WARM_COPY_UNDER_TMP ENV_FILE OUTPUT_DIRECTORY" >&2
    exit 2
fi
scratch_root=${1:A}
project=${2:A}
env_file=${3:A}
editor_mode=(-batchmode)
if [[ ${REHEAR_P1_EDITOR_INTERACTIVE:-0} == 1 ]]; then editor_mode=(); fi
output=${4:A}
runner=${0:A:h}
root=${runner:h:h:h}
python=${REHEAR_P1_PYTHON:-python3}
editor=${REHEAR_P1_EDITOR:-/Applications/Unity/Hub/Editor/6000.3.9f1/Unity.app/Contents/MacOS/Unity}
fixtures="$root/experiments/p2-vad/dist/fixtures.zip"
desktop_mode=${REHEAR_P1_DESKTOP_MODE:-}
prepare_options=()
server_options=()
if [[ -n $desktop_mode ]]; then
    [[ $desktop_mode == sample || $desktop_mode == mic ]]
    prepare_options=(--desktop)
    if [[ $desktop_mode == mic ]]; then prepare_options+=(--skip-fixtures); fi
    server_options=(--redact-content)
    if [[ -e "$project/Assets/RehearDesktopTest.cs" || -e "$project/Temp/UnityLockfile" ]]; then
        echo "The P1 Unity copy is in use: $project" >&2
        exit 1
    fi
fi
test -f "$project/ProjectSettings/ProjectVersion.txt"
mkdir -p "$output"
if [[ ${REHEAR_P1_EDITOR_NATIVE:-0} != 1 ]] && curl --noproxy '*' -sS http://127.0.0.1:8093/openapi.json -o /dev/null 2>/dev/null; then
    echo "Loopback port 8093 is already in use." >&2
    exit 1
fi
overlay_started=1
server=
cleanup() {
    if [[ -n $server ]]; then
        /bin/kill -TERM "$server" 2>/dev/null || true
        wait "$server" || true
    fi
    if [[ -n $overlay_started ]]; then
        "$python" "$runner/prepare.py" "$scratch_root" "$project" "$output" "$fixtures" "${prepare_options[@]}" --restore
    fi
}
trap cleanup EXIT
"$python" "$runner/prepare.py" "$scratch_root" "$project" "$output" "$fixtures" "${prepare_options[@]}"
if [[ ${REHEAR_P1_EDITOR_NATIVE:-0} == 1 ]]; then
    env -u REHEAR_P1_EDITOR_FIXTURES "$editor" "${editor_mode[@]}" -projectPath "$project" \
        -runTests -testPlatform PlayMode -assemblyNames Rehear.Evc.Tests.PlayMode \
        -testFilter P1LiveSceneTests.NativeMicrophone \
        -testResults "$output/playmode.xml" -logFile "$output/editor.log"
    exit
fi
test -r "$env_file"
cd "$root/backend"
env PYTHONPATH="$root/backend:$root/experiments/p1-live" REHEAR_ODI_DB_PATH="$output/unused-test.db" \
    "$python" "$runner/server.py" --env-file "$env_file" "${server_options[@]}" > "$output/server.log" 2>&1 &
server=$!
for attempt in {1..150}; do
    kill -0 "$server"
    if curl --noproxy '*' -fsS http://127.0.0.1:8093/openapi.json -o /dev/null 2>/dev/null; then
        break
    fi
    sleep .10
done
curl --noproxy '*' -fsS http://127.0.0.1:8093/openapi.json -o /dev/null
if [[ -n $desktop_mode ]]; then
    desktop_fixtures=
    if [[ $desktop_mode == sample ]]; then desktop_fixtures="$output/wav"; fi
    # Meta's Editor callback looks for an SDK even when no Android build is involved.
    mkdir -p "$output/no-android-sdk"
    env ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-$output/no-android-sdk}" \
        REHEAR_P1_EDITOR_DESKTOP=1 REHEAR_P1_EDITOR_FIXTURES="$desktop_fixtures" \
        "$editor" -projectPath "$project" -buildTarget StandaloneOSX \
        -executeMethod RehearDesktopTest.Open -logFile "$output/editor.log"
    exit
fi
env REHEAR_P1_EDITOR_FIXTURES="$output/wav" REHEAR_P1_EDITOR_OUTPUT="$output" \
    "$editor" "${editor_mode[@]}" -projectPath "$project" -runTests -testPlatform PlayMode \
    -assemblyNames Rehear.Evc.Tests.PlayMode -testFilter P1LiveSceneTests.PresentationToFeedback \
    -testResults "$output/playmode.xml" -logFile "$output/editor.log"
