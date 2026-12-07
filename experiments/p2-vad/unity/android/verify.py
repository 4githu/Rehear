"""Verify the Android ARM64 VAD build or its inclusion in a Unity APK."""
import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
from struct import pack
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

BRIDGE = "librehear_vad.so"
RUNTIME = "libonnxruntime.so"
ABI = "arm64-v8a"
EXPORTS = {"rehear_vad_create", "rehear_vad_destroy", "rehear_vad_reset", "rehear_vad_score"}


def inspect(directory, readelf):
    paths = {name: directory / name for name in (BRIDGE, RUNTIME)}
    evidence = {}
    for name, path in paths.items():
        result = subprocess.check_output([str(readelf), "-h", "-d", "--dyn-syms", "-W", str(path)], text=True)
        if not re.search(r"Machine:\s+AArch64", result) or not re.search(r"Type:\s+DYN", result):
            raise ValueError(f"{name} is not an Android ARM64 shared library")
        imports = re.findall(r"\(NEEDED\)\s+Shared library: \[([^]]+)\]", result)
        evidence[name] = dict(sha256=sha256(path.read_bytes()).hexdigest(), needed=imports)
        if name == BRIDGE:
            exports = {line.split()[-1] for line in result.splitlines() if re.search(r"\bGLOBAL\b.*\brehear_vad_", line)}
            if exports != EXPORTS or RUNTIME not in imports or "OrtGetApiBase@VERS_1.22.0" not in result:
                raise ValueError("Unexpected Android bridge exports or ONNX Runtime link")
            evidence[name]["exported"] = sorted(exports)
        elif "OrtGetApiBase@@VERS_1.22.0" not in result:
            raise ValueError("Unexpected ONNX Runtime shared library API version")
    return evidence


def model_evidence(paths, read, model):
    data = model.read_bytes()
    matches = [str(path) for path in paths if data in read(path)]
    if not matches:
        raise ValueError("The exact pinned Silero model is missing from the player resources")
    return {"model_sha256": sha256(data).hexdigest(), "model_assets": matches}


def verify(apk, native, readelf, model, gradle, mode=None):
    evidence = {"abi": ABI, "native": inspect(native, readelf)}
    if gradle:
        root = gradle / "unityLibrary/src/main"
        evidence["generated_gradle_project"] = {"native": inspect(root / "jniLibs" / ABI, readelf)}
        if model:
            paths = [item.relative_to(root) for item in (root / "assets/bin/Data").iterdir()
                     if item.is_file() and item.stat().st_size >= model.stat().st_size]
            evidence["generated_gradle_project"].update(model_evidence(paths, lambda path: (root / path).read_bytes(), model))
    if apk:
        with TemporaryDirectory(prefix="rehear-android-libs-") as directory, ZipFile(apk) as bundle:
            extracted = Path(directory)
            for name in (BRIDGE, RUNTIME):
                (extracted / name).write_bytes(bundle.read(f"lib/{ABI}/{name}"))
            with apk.open("rb") as stream:
                digest = file_digest(stream, "sha256").hexdigest()
            evidence["apk"] = {"sha256": digest, "bytes": apk.stat().st_size, "native": inspect(extracted, readelf)}
            if model:
                paths = [item.filename for item in bundle.infolist() if item.filename.startswith("assets/bin/Data/")
                         and item.file_size >= model.stat().st_size]
                evidence["apk"].update(model_evidence(paths, bundle.read, model))
            if mode:
                # Unity TextAsset stores a length-prefixed, aligned name followed by its bytes.
                payload = (mode + "\n").encode()
                needle = pack("<i", 13) + b"RehearVadMode\0\0\0" + pack("<i", len(payload)) + payload
                for item in bundle.infolist():
                    if (item.filename.startswith("assets/bin/Data/") and item.file_size < 90_000_000
                            and needle in bundle.read(item)):
                        evidence["apk"]["vad_mode"] = mode
                        break
                else:
                    raise ValueError(f"The APK is missing the RehearVadMode {mode} TextAsset")
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("readelf", type=Path)
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--gradle-project", type=Path)
    parser.add_argument("--vad-mode", choices=("off", "observe", "play"))
    args = parser.parse_args()
    if args.vad_mode and not args.apk:
        parser.error("--vad-mode requires --apk")
    print(json.dumps(verify(args.apk, args.native, args.readelf, args.model, args.gradle_project, args.vad_mode),
                     indent=2))
