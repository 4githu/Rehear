#!/bin/zsh
set -euo pipefail
if [[ $# != 5 ]]; then
    echo "Usage: $0 DISPOSABLE_UNITY_COPY SDK NDK JDK OUTPUT_DIRECTORY" >&2
    exit 2
fi
project=${1:A}
sdk=${2:A}
ndk=${3:A}
jdk=${4:A}
output=${5:A}
runner=${0:A:h}
editor=${REHEAR_P1_EDITOR:-/Applications/Unity/Hub/Editor/6000.3.9f1/Unity.app/Contents/MacOS/Unity}
[[ "$project" == /private/tmp/* && -d "$project/Assets/Editor" ]]
test -x "$sdk/cmdline-tools/latest/bin/sdkmanager"
test -f "$ndk/source.properties"
test -x "$jdk/bin/java"
mkdir -p "$output/user" "$output/gradle"
cp "$runner/RehearAndroidAcceptance.cs" "$project/Assets/Editor/"
env ANDROID_SDK_ROOT="$sdk" ANDROID_HOME="$sdk" ANDROID_USER_HOME="$output/user" \
    GRADLE_USER_HOME="$output/gradle" JAVA_HOME="$jdk" PATH="$sdk/platform-tools:$PATH" \
    REHEAR_ANDROID_OUTPUT="$output" REHEAR_ANDROID_SDK="$sdk" REHEAR_ANDROID_NDK="$ndk" REHEAR_ANDROID_JDK="$jdk" \
    "$editor" -batchmode -nographics -quit -buildTarget Android -projectPath "$project" \
    -executeMethod RehearAndroidAcceptance.Build -logFile "$output/unity-android.log"
apk="$output/Rehear-ARM64-acceptance.apk"
test -s "$apk"
unzip -Z1 "$apk" | rg '^lib/arm64-v8a/(librehear_vad|libonnxruntime)\.so$'
