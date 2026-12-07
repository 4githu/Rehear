using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Android;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;

public static class RehearAndroidAcceptance
{
    public static void Build()
    {
        var output = RequireEnvironment("REHEAR_ANDROID_OUTPUT");
        if (!File.Exists("Assets/Plugins/Android/libs/arm64-v8a/librehear_vad.so") ||
            !File.Exists("Assets/Plugins/Android/libs/arm64-v8a/libonnxruntime.so"))
            throw new BuildFailedException("The ARM64 VAD bridge and ONNX Runtime are required.");

        var originalSdk = AndroidExternalToolsSettings.sdkRootPath;
        var originalNdk = AndroidExternalToolsSettings.ndkRootPath;
        var originalJdk = AndroidExternalToolsSettings.jdkRootPath;
        try
        {
            AndroidExternalToolsSettings.sdkRootPath = RequireEnvironment("REHEAR_ANDROID_SDK");
            AndroidExternalToolsSettings.ndkRootPath = RequireEnvironment("REHEAR_ANDROID_NDK");
            AndroidExternalToolsSettings.jdkRootPath = RequireEnvironment("REHEAR_ANDROID_JDK");

            if (PlayerSettings.GetScriptingBackend(NamedBuildTarget.Android) != ScriptingImplementation.IL2CPP ||
                PlayerSettings.Android.targetArchitectures != AndroidArchitecture.ARM64)
                throw new BuildFailedException("The project must target Android ARM64 with IL2CPP.");

            EditorUserBuildSettings.buildAppBundle = false;
            EditorUserBuildSettings.exportAsGoogleAndroidProject = false;
            var build = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = EditorBuildSettings.scenes.Where(scene => scene.enabled).Select(scene => scene.path).ToArray(),
                target = BuildTarget.Android,
                locationPathName = Path.Combine(output, "Rehear-ARM64-acceptance.apk"),
                options = BuildOptions.Development,
            });
            var summary = build.summary;
            Debug.Log($"[Acceptance Android] result={summary.result} errors={summary.totalErrors} warnings={summary.totalWarnings} bytes={summary.totalSize} duration={summary.totalTime}");
            if (summary.result != BuildResult.Succeeded)
                throw new BuildFailedException("Android ARM64 player build failed.");
        }
        finally
        {
            var builtIn = Path.GetFullPath(Path.Combine(EditorApplication.applicationContentsPath, "../../PlaybackEngines/AndroidPlayer"));
            AndroidExternalToolsSettings.sdkRootPath = RestorePath(originalSdk, builtIn, "SDK");
            AndroidExternalToolsSettings.ndkRootPath = RestorePath(originalNdk, builtIn, "NDK");
            AndroidExternalToolsSettings.jdkRootPath = RestorePath(originalJdk, builtIn, "OpenJDK");
        }
    }

    private static string RestorePath(string original, string builtIn, string component) =>
        original == Path.Combine(builtIn, component) || !Directory.Exists(original) ? "" : original;

    private static string RequireEnvironment(string name) =>
        Environment.GetEnvironmentVariable(name) ?? throw new BuildFailedException($"Set {name} first.");
}
