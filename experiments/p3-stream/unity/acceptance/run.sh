#!/bin/zsh
set -euo pipefail
if [[ $# != 2 ]]; then
    echo "Usage: $0 PREPARED_UNITY_COPY OUTPUT_DIRECTORY" >&2
    exit 2
fi
project=${1:A}
output=${2:A}
runner=${0:A:h}
root=${runner:h:h:h:h}
editor=${REHEAR_P1_EDITOR:-/Applications/Unity/Hub/Editor/6000.3.9f1/Unity.app/Contents/MacOS/Unity}
python=${REHEAR_P1_PYTHON:-python3}
if curl --noproxy '*' -sS http://127.0.0.1:8093/openapi.json -o /dev/null 2>/dev/null; then
    echo "Loopback port 8093 is in use." >&2
    exit 1
fi
"$python" "$runner/install.py" "$project" "$root/experiments/p2-vad/dist/fixtures.zip" "$output"
env -u OPENAI_API_KEY -u DEEPGRAM_API_KEY PYTHONPATH="$root/backend" REHEAR_ODI_DB_PATH="$output/unused-test.db" \
    PYTHONDONTWRITEBYTECODE=1 "$python" "$runner/server.py" > "$output/server.log" 2>&1 &
server=$!
cleanup() { kill -TERM "$server" 2>/dev/null || true; wait "$server" 2>/dev/null || true; }
trap cleanup EXIT
for attempt in {1..150}; do
    kill -0 "$server"
    if curl --noproxy '*' -fsS http://127.0.0.1:8093/openapi.json -o /dev/null 2>/dev/null; then break; fi
    sleep .1
done
curl --noproxy '*' -fsS http://127.0.0.1:8093/openapi.json -o /dev/null
env REHEAR_ACCEPTANCE_OUTPUT="$output" "$editor" -batchmode -projectPath "$project" -buildTarget StandaloneOSX \
    -runTests -testPlatform PlayMode -assemblyNames Rehear.Evc.Tests.PlayMode \
    -testFilter "${REHEAR_ACCEPTANCE_FILTER:-RehearAcceptanceTests}" -testResults "$output/playmode.xml" -logFile "$output/editor.log"
