"""Build the Unity bridge with the signed-off ONNX Runtime Android AAR headers."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

AAR_SHA256 = "04a4617a9c797cf49225595e45b5546081cb34c86ac817581141577d3b7dbfe2"
SOURCE = Path(__file__).resolve().parent / "native/rehear_vad.c"


def build(args):
    if sha256(args.aar.read_bytes()).hexdigest() != AAR_SHA256:
        raise ValueError("Expected the official ONNX Runtime Android 1.22.0 artifact.")
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="rehear-vad-headers-") as directory, ZipFile(args.aar) as bundle:
        directory = Path(directory)
        header = directory / "onnxruntime_c_api.h"
        header.write_bytes(bundle.read("headers/" + header.name))
        shared = ["-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", "-I", str(directory), str(SOURCE)]
        if args.macos_ort:
            runtime = args.output / "libonnxruntime.1.dylib"
            shutil.copyfile(args.macos_ort, runtime)
            subprocess.run(["clang", *shared, "-dynamiclib", "-Wl,-rpath,@loader_path", str(runtime),
                            "-o", str(args.output / "librehear_vad.dylib")], check=True)
        if args.android_clang:
            runtime = args.output / "libonnxruntime.so"
            runtime.write_bytes(bundle.read("jni/arm64-v8a/" + runtime.name))
            subprocess.run([str(args.android_clang), *shared, "-fPIC", "-shared", str(runtime),
                            "-o", str(args.output / "librehear_vad.so")], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aar", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--macos-ort", type=Path)
    parser.add_argument("--android-clang", type=Path)
    arguments = parser.parse_args()
    if not arguments.macos_ort and not arguments.android_clang:
        parser.error("select at least one native target")
    build(arguments)
