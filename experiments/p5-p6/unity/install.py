"""Install the optional coaching and approved fact search panel into a Unity copy."""
import argparse
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / "p2-vad/unity"))
from install import patch


def install(project):
    changes = {}
    patch(project, "Contracts/EvcContracts.cs", [(
        "        public AIInsight ai_insight;\n", """        public AIInsight ai_insight;
        public Rehear.Evc.Report.CoachingPreviewData coaching;
""",
    )], changes)
    patch(project, "Transport/UnityWebRequestEvcApiClient.cs", [(
        """            using (var webRequest = CreateJsonPost(
                       config.BuildApiUrl("/sessions/" + UnityWebRequest.EscapeURL(sessionId) + "/finish"),""",
        """#if UNITY_EDITOR
            if (Rehear.Evc.Report.CoachingPreview.Enabled)
                body = body.TrimEnd('}') + ",\\"coaching_rubric\\":true}";
#endif
            using (var webRequest = CreateJsonPost(
                       config.BuildApiUrl("/sessions/" + UnityWebRequest.EscapeURL(sessionId) + "/finish"),""",
    ), (
        """                Configure(webRequest, token);
                var response = await SendAndReadAsync<ReportFinishResponse>(webRequest, cancellationToken);""",
        """                Configure(webRequest, token);
#if UNITY_EDITOR
                if (Rehear.Evc.Report.CoachingPreview.Enabled)
                    webRequest.timeout = Math.Max(webRequest.timeout, 65);
#endif
                var response = await SendAndReadAsync<ReportFinishResponse>(webRequest, cancellationToken);""",
    )], changes)
    patch(project, "Presentation/PresentationFlowController.cs", [(
        "            CurrentReport =\n                await reportService.FinishAfterLastSegmentAsync(",
        """#if UNITY_EDITOR
            var reportSession = PresentationSessionContext.Current;
            Rehear.Evc.Report.CoachingPreview.Attach(environmentConfig.BuildApiUrl(
                "/sessions/" + reportSession.SessionId + "/report"), reportSession.SessionToken);
#endif
            CurrentReport =
                await reportService.FinishAfterLastSegmentAsync(""",
    )], changes)
    for path, data in changes.items():
        path.write_bytes(data)
    source = ROOT / "CoachingPreview.cs"
    shutil.copyfile(source, project / "Assets/02_Scripts/Evc/Report" / source.name)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("project", type=Path)
    install(args.parse_args().project)
