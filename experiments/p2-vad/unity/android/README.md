# Android ARM64 빌드 검증

Unity 6000.3.9f1용 Android NDK r27c(27.2.12479018), 공식 ONNX Runtime Android 1.22.0 AAR의 헤더와 ARM64 런타임으로 VAD 브리지를 빌드했다. `llvm-readelf`에서 ELF64/AArch64, `OrtGetApiBase@VERS_1.22.0` 링크, Unity P/Invoke 진입점 4개를 확인했다. Unity가 생성한 Android Gradle 프로젝트에도 두 라이브러리와 고정 Silero 모델의 정확한 바이트가 들어갔다. [네이티브 검증](arm64-bridge.json) · [Gradle 프로젝트 검증](arm64-generated-player.json)

Android IL2CPP의 전체 빌드에는 Unity Android Build Support, SDK의 명령줄 도구 16.0과 빌드 도구 36.0.0, Android SDK Platform 34/35, CMake 3.22.1, OpenJDK 17, NDK r27c를 사용한다. 빌드 스크립트는 임시 Unity 복사본만 수정하며 Editor의 SDK·NDK·JDK 설정을 빌드 후 복원한다.

```sh
native=/tmp/rehear-android-libs
ndk=/tmp/android-ndk-r27c
tools="$ndk/toolchains/llvm/prebuilt/darwin-x86_64/bin"
python3 experiments/p2-vad/unity/build_native.py --aar /tmp/onnxruntime-android-1.22.0.aar \
  --output "$native" --android-clang "$tools/aarch64-linux-android26-clang"
python3 experiments/p2-vad/unity/android/verify.py "$native" "$tools/llvm-readelf"

project=/tmp/rehear-android-copy
mkdir -p "$project/Assets/Plugins/Android/libs/arm64-v8a"
cp "$native/"*.so "$project/Assets/Plugins/Android/libs/arm64-v8a/"
experiments/p2-vad/unity/android/run.sh "$project" /tmp/android-sdk "$ndk" /tmp/openjdk-17 /tmp/rehear-apk
python3 experiments/p2-vad/unity/android/verify.py "$native" "$tools/llvm-readelf" \
  --apk /tmp/rehear-apk/Rehear-ARM64-acceptance.apk \
  --model "$project/Assets/Resources/RehearSilero.bytes"
```

Quest에서 APK를 구동해 모델 로드와 실제 마이크 입력, 프레임 시간, 발열을 확인하는 단계가 남아 있다.

2026-12-04 최종 개발용 APK에 `play` 설정을 넣었다. 빌드 성공, v2 서명, ARM64 라이브러리와 고정 모델 포함을 확인했다. 위 검증 명령에 `--vad-mode play`를 추가하면 APK 안의 설정 값도 검사한다. 이 파일에는 P2 로컬 반응과 Unity 재생 및 코드 정리를 포함했다. 실험용 스트리밍과 의미 반응을 체험하려면 Editor 실행 명령을 사용한다. [APK 검증](arm64-apk.json) · [서명 검증](apk-signing.txt) · [로컬 APK](../../dist/Rehear-ARM64-acceptance.apk)
