#!/bin/zsh
set -euo pipefail

mode=sample
case ${1:-} in
    '') ;;
    --mic) mode=mic ;;
    *) print -u2 "Usage: $0 [--mic]"; exit 2 ;;
esac

runner=${0:A:h}
root=${runner:h:h:h}
source_project=${REHEAR_P1_UNITY_SOURCE:-/Users/user1/Rehear-unity}
working=${REHEAR_P1_DESKTOP_DIR:-/tmp/rehear-p1-desktop}
secrets=${REHEAR_P1_ENV_FILE:-$HOME/.secrets/rehear.env}
mkdir -p "$working"

if [[ ! -r $secrets ]]; then
    print -u2 "Missing API settings file: $secrets"
    exit 1
fi
if [[ ! -f "$source_project/ProjectSettings/ProjectVersion.txt" ]]; then
    print -u2 "Unity project not found: $source_project"
    exit 1
fi
revision=${REHEAR_P1_COPY_REVISION:-$(/usr/bin/git -C "$source_project" rev-parse --short HEAD)}
project=${REHEAR_P1_UNITY_COPY:-$working/Unity-$revision}
if [[ ! -f "$project/ProjectSettings/ProjectVersion.txt" ]]; then
    staging=$(mktemp -d "$working/unity-copy.XXXXXX")
    for directory in Assets Packages ProjectSettings; do
        /bin/cp -cR "$source_project/$directory" "$staging/"
    done
    mv "$staging" "$project"
fi

if [[ -z ${REHEAR_P1_PYTHON:-} ]]; then
    if [[ -x /tmp/rehear-p1-backend/venv/bin/python ]]; then
        export REHEAR_P1_PYTHON=/tmp/rehear-p1-backend/venv/bin/python
    else
        export REHEAR_P1_PYTHON="$working/venv/bin/python"
        if [[ ! -f "$working/venv/.rehear-dependencies" ]]; then
            python3 -m venv "$working/venv"
            "$REHEAR_P1_PYTHON" -m pip install -r "$root/backend/requirements-evc-dev.txt"
            touch "$working/venv/.rehear-dependencies"
        fi
    fi
fi

output=$(mktemp -d "$working/session.XXXXXX")
print "Re:hear P1 Desktop ($mode)"
print "Logs: $output"
export REHEAR_P1_DESKTOP_MODE="$mode"
exec /bin/zsh "$runner/run.sh" "$source_project" "$project" "$secrets" "$output"
