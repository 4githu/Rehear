using System;
using System.Text;
using System.Threading.Tasks;
using Rehear.Evc.Presentation;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;

namespace Rehear.Evc.Report
{
    [Serializable] public sealed class CoachingPreviewData
    {
        public string status;
        public CoachingCriterionPreview[] criteria;
    }

    [Serializable] public sealed class CoachingCriterionPreview
    {
        public string label, reason, next_practice;
        public int score;
        public CoachingCitationPreview[] citations;
    }

    [Serializable] public sealed class CoachingCitationPreview
    {
        public string kind, quote;
        public float client_time_s;
    }

#if UNITY_EDITOR
    internal sealed class CoachingPreview : MonoBehaviour
    {
        internal static bool Enabled => Environment.GetEnvironmentVariable("REHEAR_COACHING_RUBRIC") == "1";

        private string endpoint;
        private string token;
        private bool busy;
        private string error;
        private Vector2 scroll;
        private FactClaim[] claims;
        private FactClaim pending;
        private FactResult result;
        private Font font;
        private GUIStyle label;
        private GUIStyle claimButton;

        internal static void Attach(string baseEndpoint, string sessionToken)
        {
            if (!Enabled)
                return;
            string factEndpoint = baseEndpoint + "/fact-check";
            var previous = FindFirstObjectByType<CoachingPreview>();
            if (previous)
            {
                if (previous.endpoint == factEndpoint && previous.token == sessionToken)
                    return;
                previous.gameObject.SetActive(false);
                Destroy(previous.gameObject);
            }
            var owner = new GameObject("Rehear Coaching Preview");
            DontDestroyOnLoad(owner);
            var preview = owner.AddComponent<CoachingPreview>();
            preview.endpoint = factEndpoint;
            preview.token = sessionToken;
        }

        private void OnDestroy()
        {
            if (font) Destroy(font);
        }

        private void OnGUI()
        {
            if (SceneManager.GetActiveScene().name != "Scene_03_Feedback")
                return;
            var coaching = RuntimeReportData.Report?.coaching;
            if (coaching == null)
                return;
            if (label == null)
            {
                font = Font.CreateDynamicFontFromOSFont(new[] { "Apple SD Gothic Neo", "Arial Unicode MS" }, 15);
                label = new GUIStyle(GUI.skin.label) { wordWrap = true, font = font };
                claimButton = new GUIStyle(GUI.skin.button) { wordWrap = true, font = font };
            }
            int width = Mathf.Min(460, Screen.width / 2 - 8);
            if (width < 120)
                return;
            var bounds = new Rect(Screen.width - width - 8, 12, width, Screen.height - 24);
            if (Event.current.type == EventType.Repaint)
            {
                var color = GUI.color;
                GUI.color = new Color(.10f, .10f, .10f, .98f);
                GUI.DrawTexture(bounds, Texture2D.whiteTexture);
                GUI.color = color;
            }
            GUILayout.BeginArea(bounds, GUI.skin.box);
            scroll = GUILayout.BeginScrollView(scroll);
            GUILayout.Label("전체 발표 코칭", label);
            if (coaching.status == "ready" && coaching.criteria != null)
            {
                foreach (var criterion in coaching.criteria)
                {
                    string grade = criterion.score > 0 ? criterion.score + "/5" : "미평가";
                    GUILayout.Label(criterion.label + "  " + grade, label);
                    GUILayout.Label(criterion.reason + "\n다음 연습 · " + criterion.next_practice, label);
                    foreach (var citation in criterion.citations ?? Array.Empty<CoachingCitationPreview>())
                    {
                        string time = citation.kind == "qa" ? "질의응답" : FormatTime(citation.client_time_s);
                        GUILayout.Label(time + "  " + (citation.quote ?? "관측된 전달 지표"), label);
                    }
                }
            }
            else
                GUILayout.Label("추가 코칭을 표시할 수 없습니다. 기본 리포트를 확인하세요.", label);

            if (!busy && claims == null && GUILayout.Button("출처를 확인할 발언 보기"))
                _ = LoadClaims();
            foreach (var claim in claims ?? Array.Empty<FactClaim>())
                if (!busy && GUILayout.Button(FormatTime(claim.start_sec) + "–" + FormatTime(claim.end_sec)
                    + "  " + claim.quote, claimButton))
                    pending = claim;
            if (claims?.Length == 0)
                GUILayout.Label("확인할 수치·날짜·인과 발언이 없습니다.", label);
            if (!busy && pending != null)
            {
                GUILayout.Label("공개할 수 있는 발언이면 아래 버튼으로 승인하세요. 선택한 문장만 외부 검색에 전달됩니다.", label);
                if (GUILayout.Button("이 발언을 공개 검색에 보내기"))
                    _ = CheckClaim(pending);
                if (GUILayout.Button("취소"))
                    pending = null;
            }
            if (busy) GUILayout.Label("출처 확인 중…", label);
            if (error != null) GUILayout.Label(error, label);
            if (result != null)
            {
                string status = result.status switch
                {
                    "supported" => "지지", "refuted" => "반박", "conflicting" => "상충",
                    "unavailable" => "확인 불가", "out_of_scope" => "검증 범위 밖", _ => "근거 부족"
                };
                GUILayout.Label(status + " · " + result.claim?.quote, label);
                foreach (var source in result.sources ?? Array.Empty<FactSource>())
                {
                    string published = string.IsNullOrEmpty(source.published_on) ? "" : " · 발행 " + source.published_on;
                    GUILayout.Label(source.title + published + " · 조회 " + source.retrieved_on, label);
                    GUILayout.Label(source.excerpt, label);
                    if (Uri.TryCreate(source.url, UriKind.Absolute, out var uri) && uri.Scheme == "https" &&
                        GUILayout.Button("공식 출처 열기"))
                        Application.OpenURL(uri.AbsoluteUri);
                }
            }
            GUILayout.EndScrollView();
            GUILayout.EndArea();
        }

        private static string FormatTime(float seconds) =>
            TimeSpan.FromSeconds(Math.Max(0, seconds)).ToString(@"mm\:ss");

        private Task LoadClaims() => Request(null, body =>
            claims = JsonUtility.FromJson<ClaimList>("{\"claims\":" + body + "}").claims);

        private Task CheckClaim(FactClaim claim)
        {
            pending = null;
            return Request(JsonUtility.ToJson(new FactRequest
            {
                evidence_id = claim.evidence_id, quote = claim.quote, public_claim_consent = true
            }), body => result = JsonUtility.FromJson<FactResult>(body));
        }

        private async Task Request(string body, Action<string> handle)
        {
            busy = true;
            error = null;
            try
            {
                using var request = body == null ? UnityWebRequest.Get(endpoint) :
                    new UnityWebRequest(endpoint, UnityWebRequest.kHttpVerbPOST, new DownloadHandlerBuffer(),
                        new UploadHandlerRaw(Encoding.UTF8.GetBytes(body)));
                request.timeout = 45;
                request.SetRequestHeader("X-EVC-Session-Token", token);
                if (body != null) request.SetRequestHeader("Content-Type", "application/json");
                var operation = request.SendWebRequest();
                while (!operation.isDone)
                {
                    destroyCancellationToken.ThrowIfCancellationRequested();
                    await Task.Yield();
                }
                if (request.result == UnityWebRequest.Result.Success)
                    handle(request.downloadHandler.text);
                else
                    error = "출처 확인 요청에 실패했습니다. 기존 코칭 결과를 사용할 수 있습니다.";
            }
            catch (Exception failure) when (failure is ArgumentException || failure is InvalidOperationException)
            {
                error = "출처 확인 결과를 읽을 수 없습니다.";
            }
            catch (OperationCanceledException) { }
            finally { busy = false; }
        }

        [Serializable] private sealed class ClaimList { public FactClaim[] claims; }
        [Serializable] private sealed class FactClaim { public string evidence_id, quote; public float start_sec, end_sec; }
        [Serializable] private sealed class FactRequest { public string evidence_id, quote; public bool public_claim_consent; }
        [Serializable] private sealed class FactResult { public string status; public FactClaim claim; public FactSource[] sources; }
        [Serializable] private sealed class FactSource { public string url, title, excerpt, retrieved_on, published_on; }
    }
#endif
}
