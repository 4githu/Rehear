#if UNITY_EDITOR
using System;
using System.Linq;
using Rehear.Evc.Audience;
using Rehear.Evc.Data;
using Rehear.Evc.Presentation;
using TMPro;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

public sealed class RehearDesktopTest : MonoBehaviour
{
    private const string PresentationScene = "Scene_02_Presentation";
    private const string PresentationPath = "Assets/01_Scene/" + PresentationScene + ".unity";
    private const string EnabledKey = "Rehear.P1Desktop.Enabled";
    private const string Title = "야간 통학 버스 개선 발표";
    private const string Pin = "0123";
    private const string Script = "야간 통학 버스의 대기시간을 줄이기 위한 제안입니다.";
    private static bool IsDesktopLaunch => Environment.GetEnvironmentVariable("REHEAR_P1_EDITOR_DESKTOP") == "1";
    private static string VerificationOutput => Environment.GetEnvironmentVariable("REHEAR_P1_DESKTOP_VERIFY");

    private PresentationController presentation;
    private PresentationManager slides;
    private PresentationFlowController flow;
    private Camera view;
    private Vector3 desktopEye;
    private bool hasDesktopEye;
    private Transform[] audience = Array.Empty<Transform>();
    private float yaw;
    private float pitch;
    private bool aimAtAudience;
    private bool loggedFeedback;
    private string stateMessage;
    private GUIStyle wrapped;
    private Font font;

    [MenuItem("Rehear/P1 Desktop Test/Open Presentation")]
    public static void Open()
    {
        if (!IsDesktopLaunch)
        {
            Debug.LogError("[P1 Desktop] Launch Unity with the P1 desktop test script.");
            return;
        }
        if (EditorApplication.isPlayingOrWillChangePlaymode)
            return;
        if (!EditorApplication.ExecuteMenuItem("Rehear/PC Recording/Use Local AI Server"))
        {
            Debug.LogError("[P1 Desktop] Could not select the local server.");
            return;
        }
        EditorSceneManager.OpenScene(PresentationPath);
        SessionState.SetBool(EnabledKey, true);
        EditorApplication.EnterPlaymode();
        EditorApplication.ExecuteMenuItem("Window/General/Game");
    }

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
    private static void StartDesktopSession()
    {
        if (!IsDesktopLaunch || !SessionState.GetBool(EnabledKey, false))
            return;

        var seed = new PresentationDataDto
        {
            pin = Pin,
            presentation_title = Title,
            page_1 = new PresentationPage1Dto { duration_minutes = 2, environment_type = "classroom", qa_count = 2 },
            page_2 = new PresentationPage2Dto { presentation_script_content = Script },
            page_3 = new PresentationPage3Dto { audience_expertise = "middle", audience_interest = "middle", audience_scale = 6 }
        };
        var validation = PresentationSessionContext.Current.BeginPresentation(seed);
        if (!validation.IsValid)
        {
            Debug.LogError("[P1 Desktop] " + string.Join(" / ", validation.Errors));
            return;
        }
        RuntimeSessionData.Load(Pin, new SessionData
        {
            page_1 = new Page1
            {
                presentation_title = Title, presentation_purpose = "발표 연습", duration_minutes = 2,
                environment_type = "classroom", qa_count = 2, used_language = "ko", ui_language = "ko"
            },
            page_2 = new Page2 { presentation_script_content = Script },
            page_3 = new Page3 { audience_expertise = "middle", audience_interest = "middle", audience_scale = 6 }
        });
        RuntimeReportData.Clear();
        var controls = new GameObject("P1 Desktop Controls");
        DontDestroyOnLoad(controls);
        controls.AddComponent<RehearDesktopTest>();
    }

    private void OnEnable() => SceneManager.sceneLoaded += OnSceneLoaded;

    private void OnDisable()
    {
        SceneManager.sceneLoaded -= OnSceneLoaded;
        if (flow)
            flow.StateChanged -= OnFlowState;
        if (font)
            Destroy(font);
    }

    private void OnSceneLoaded(Scene scene, LoadSceneMode mode)
    {
        if (flow)
            flow.StateChanged -= OnFlowState;
        presentation = FindFirstObjectByType<PresentationController>();
        slides = FindFirstObjectByType<PresentationManager>();
        flow = FindFirstObjectByType<PresentationFlowController>();
        view = null;
        hasDesktopEye = false;
        stateMessage = null;
        audience = FindObjectsByType<AudienceAgent>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
            .Select(agent => agent.transform).ToArray();
        aimAtAudience = audience.Length > 0;
        if (flow)
            flow.StateChanged += OnFlowState;
        Debug.Log("[P1 Desktop] Scene " + scene.name);
        if (scene.name == PresentationScene && !string.IsNullOrEmpty(VerificationOutput))
            StartCoroutine(VerifyControls());
    }

    private void OnFlowState(PresentationFlowState state, string message)
    {
        stateMessage = message;
        Debug.Log("[P1 Desktop] Flow " + state);
    }

    private void Update()
    {
        var keyboard = Keyboard.current;
        if (keyboard != null)
        {
            if (keyboard.rKey.wasPressedThisFrame)
                aimAtAudience = true;
            if (keyboard.enterKey.wasPressedThisFrame || keyboard.numpadEnterKey.wasPressedThisFrame)
            {
                var action = PrimaryAction(out var label);
                if (action != null)
                {
                    Debug.Log("[P1 Desktop] Enter " + label);
                    action();
                }
            }
            if (keyboard.fKey.wasPressedThisFrame)
                FinishPresentation();
            if (keyboard.pKey.wasPressedThisFrame)
                PausePresentation();
            if (keyboard.escapeKey.wasPressedThisFrame)
                ConfirmationButton(0)?.onClick.Invoke();
            if (slides && keyboard.leftArrowKey.wasPressedThisFrame)
                MoveSlide(false);
            if (slides && keyboard.rightArrowKey.wasPressedThisFrame)
                MoveSlide(true);
        }

        if (!loggedFeedback && RuntimeReportData.Report?.score != null)
        {
            loggedFeedback = true;
            Debug.Log("[P1 Desktop] Feedback score " + RuntimeReportData.Report.score.overall_score);
        }
    }

    private void LateUpdate()
    {
        if (!view)
        {
            var sceneCamera = Camera.main;
            if (!sceneCamera)
                return;
            view = new GameObject("P1 Desktop Camera").AddComponent<Camera>();
            view.fieldOfView = 74f;
            view.nearClipPlane = .05f;
            view.farClipPlane = sceneCamera.farClipPlane;
            view.stereoTargetEye = StereoTargetEyeMask.None;
            view.cullingMask = sceneCamera.cullingMask & ~(1 << 5);
            view.depth = Camera.allCameras.Max(camera => camera.depth) + 1;
            view.transform.SetPositionAndRotation(sceneCamera.transform.position, sceneCamera.transform.rotation);
            var rotation = sceneCamera.transform.eulerAngles;
            yaw = rotation.y;
            pitch = Mathf.DeltaAngle(0f, rotation.x);
        }

        if (aimAtAudience)
        {
            AimAtAudience();
            aimAtAudience = false;
        }

        var mouse = Mouse.current;
        if (mouse != null && mouse.rightButton.isPressed)
        {
            var movement = mouse.delta.ReadValue();
            yaw += movement.x * .18f;
            pitch = Mathf.Clamp(pitch - movement.y * .18f, -75f, 75f);
        }
        var orientation = Quaternion.Euler(pitch, yaw, 0f);
        if (hasDesktopEye)
            view.transform.SetPositionAndRotation(desktopEye, orientation);
        else
            view.transform.rotation = orientation;
    }

    private void AimAtAudience()
    {
        if (audience.Length == 0)
            return;
        var center = Vector3.zero;
        var count = 0;
        foreach (var member in audience)
        {
            if (!member || !member.gameObject.activeInHierarchy)
                continue;
            center += member.position;
            count++;
        }
        if (count == 0)
            return;
        center /= count;
        var towardPresenter = Vector3.ProjectOnPlane(view.transform.position - center, Vector3.up);
        if (towardPresenter.sqrMagnitude < .01f)
            towardPresenter = audience[0].forward;
        desktopEye = center + towardPresenter.normalized * 3.5f + Vector3.up * 1.65f;
        hasDesktopEye = true;
        var direction = center + Vector3.up * 1.15f - desktopEye;
        if (direction.sqrMagnitude < .01f)
            return;
        var angle = Quaternion.LookRotation(direction).eulerAngles;
        yaw = angle.y;
        pitch = Mathf.DeltaAngle(0f, angle.x);
    }

    private static bool CanUse(Button button) => button && button.gameObject.activeInHierarchy && button.interactable;

    private Button ConfirmationButton(int index)
    {
        if (!presentation || !presentation.IsConfirmingSession)
            return null;
        var panel = GameObject.Find("Action confirmation");
        if (!panel)
            return null;
        var buttons = panel.GetComponentsInChildren<Button>(true);
        return buttons.Length > index && CanUse(buttons[index]) ? buttons[index] : null;
    }

    private Action PrimaryAction(out string label)
    {
        label = null;
        if (!presentation)
            return null;
        if (presentation.sessionReady && presentation.sessionReady.IsOpen)
        {
            label = "Continue [Enter]";
            return () =>
            {
                presentation.sessionReady.Confirm();
                aimAtAudience = true;
            };
        }

        var confirm = ConfirmationButton(1);
        if (confirm)
        {
            label = "Confirm [Enter]";
            return confirm.onClick.Invoke;
        }
        if (presentation.IsPaused)
        {
            label = "Resume [Enter]";
            return presentation.TogglePause;
        }
        if (CanUse(presentation.startPresentationButton))
        {
            label = "Start presentation [Enter]";
            return presentation.startPresentationButton.onClick.Invoke;
        }
        if (flow && (flow.State == PresentationFlowState.QuestionsReady || flow.CanRetryQuestions) &&
            CanUse(presentation.qaButton))
        {
            var currentLabel = presentation.qaButton.GetComponentInChildren<TMP_Text>(true);
            label = currentLabel ? currentLabel.text + " [Enter]" : "Q&A [Enter]";
            return presentation.qaButton.onClick.Invoke;
        }
        return null;
    }

    private void FinishPresentation()
    {
        if (flow && flow.State == PresentationFlowState.Running && presentation &&
            !presentation.IsConfirmingSession && CanUse(presentation.endPresentationButton))
            presentation.endPresentationButton.onClick.Invoke();
    }

    private void PausePresentation()
    {
        if (flow && presentation && (presentation.IsPaused || flow.State == PresentationFlowState.Running))
            presentation.TogglePause();
    }

    private void MoveSlide(bool next)
    {
        if (!slides || !presentation || presentation.IsConfirmingSession)
            return;
        if (next) slides.NextSlide();
        else slides.PrevSlide();
        Debug.Log("[P1 Desktop] Slide " + (slides.CurrentSlideIndex + 1));
    }

    private System.Collections.IEnumerator VerifyControls()
    {
        yield return new WaitForSecondsRealtime(.7f);
        yield return Press(Key.Enter);
        yield return Press(Key.Enter);
        var deadline = Time.realtimeSinceStartup + 210f;
        while (flow && flow.State != PresentationFlowState.Running && Time.realtimeSinceStartup < deadline)
            yield return null;
        if (!view || !audience.Any(member =>
        {
            var point = view.WorldToViewportPoint(member.position + Vector3.up);
            return point.z > 0 && point.x > 0 && point.x < 1 && point.y > 0 && point.y < 1;
        }))
        {
            Debug.LogError("[P1 Desktop Verify] Audience is outside the Game camera.");
            EditorApplication.Exit(1);
            yield break;
        }
        ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(VerificationOutput, "presentation.png"));
        if (flow && flow.State == PresentationFlowState.Running)
        {
            var previous = slides.CurrentSlideIndex;
            yield return Press(Key.RightArrow);
            if (slides.CurrentSlideIndex <= previous)
            {
                Debug.LogError("[P1 Desktop Verify] Right Arrow did not change the slide.");
                EditorApplication.Exit(1);
                yield break;
            }
            yield return new WaitForSecondsRealtime(13f);
            yield return Press(Key.F);
            yield return Press(Key.Escape);
            yield return Press(Key.F);
            yield return Press(Key.Enter);
            while (RuntimeReportData.Report == null && Time.realtimeSinceStartup < deadline)
            {
                if (PrimaryAction(out var label) != null && label.EndsWith(" [Enter]") &&
                    label != "Confirm [Enter]" && label != "Resume [Enter]")
                    yield return Press(Key.Enter);
                yield return new WaitForSecondsRealtime(.4f);
            }
        }
        if (RuntimeReportData.Report?.score == null)
        {
            var qa = presentation ? presentation.qaManager : null;
            var field = typeof(QuestionAnswerManager).GetField("state",
                System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
            Debug.LogError("[P1 Desktop Verify] The key-driven flow did not reach Feedback. Q&A="
                + (qa ? field?.GetValue(qa) : null) + " AudioListener.pause=" + AudioListener.pause);
            ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(VerificationOutput, "timeout.png"));
            yield return new WaitForSecondsRealtime(.5f);
            EditorApplication.Exit(1);
            yield break;
        }
        yield return new WaitForSecondsRealtime(1f);
        ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(VerificationOutput, "feedback.png"));
        yield return new WaitForSecondsRealtime(.5f);
        Debug.Log("[P1 Desktop Verify] PASS");
        EditorApplication.Exit(0);
    }

    private static System.Collections.IEnumerator Press(Key key)
    {
        var keyboard = Keyboard.current;
        InputSystem.QueueStateEvent(keyboard, new KeyboardState(key));
        yield return new WaitForSecondsRealtime(.1f);
        InputSystem.QueueStateEvent(keyboard, new KeyboardState());
        yield return new WaitForSecondsRealtime(.1f);
    }

    private void OnGUI()
    {
        if (wrapped == null)
        {
            font = Font.CreateDynamicFontFromOSFont(new[] { "Apple SD Gothic Neo", "Arial Unicode MS", "Arial" }, 13);
            wrapped = new GUIStyle(GUI.skin.label) { wordWrap = true, font = font };
        }
        var originalFont = GUI.skin.font;
        if (font)
            GUI.skin.font = font;
        var report = RuntimeReportData.Report;
        bool splitFeedback = report != null && Environment.GetEnvironmentVariable("REHEAR_COACHING_RUBRIC") == "1";
        var available = splitFeedback ? Screen.width / 2f - 24f : Screen.width - 24f;
        var width = Mathf.Min(340f, available);
        if (width < 100f)
        {
            GUI.skin.font = originalFont;
            return;
        }
        GUILayout.BeginArea(new Rect(12f, 12f, width, Screen.height - 24f));
        GUILayout.BeginVertical(GUI.skin.box);
        GUILayout.Label("Rehear P1 Desktop", EditorStyles.boldLabel);
        GUILayout.Label(!string.IsNullOrEmpty(Environment.GetEnvironmentVariable("REHEAR_P1_EDITOR_FIXTURES"))
            ? "Sample WAV input"
            : "Microphone input");
        if (report?.score != null)
        {
            GUILayout.Label("Feedback score " + report.score.overall_score);
            if (!string.IsNullOrWhiteSpace(report.ai_insight?.description))
                GUILayout.Label(report.ai_insight.description, wrapped);
        }
        else if (presentation)
        {
            GUILayout.Label("우클릭 드래그 시점 이동   R 청중 보기", wrapped);
            if (!string.IsNullOrWhiteSpace(stateMessage))
                GUILayout.Label(stateMessage, wrapped);
            var action = PrimaryAction(out var label);
            if (action != null && GUILayout.Button(label))
                action();
            var cancel = ConfirmationButton(0);
            if (cancel && GUILayout.Button("Continue presenting [Esc]"))
                cancel.onClick.Invoke();
            if (flow && flow.State == PresentationFlowState.Running && !presentation.IsConfirmingSession)
            {
                GUILayout.BeginHorizontal();
                if (GUILayout.Button("Pause [P]")) PausePresentation();
                if (GUILayout.Button("End presentation [F]")) FinishPresentation();
                GUILayout.EndHorizontal();
            }
            if (slides && !presentation.IsConfirmingSession && slides.slides?.Length > 1)
            {
                GUILayout.BeginHorizontal();
                if (GUILayout.Button("Previous [←]")) MoveSlide(false);
                GUILayout.Label((slides.CurrentSlideIndex + 1) + " / " + slides.slides.Length);
                if (GUILayout.Button("Next [→]")) MoveSlide(true);
                GUILayout.EndHorizontal();
            }
            if (action == null && flow && !presentation.IsConfirmingSession)
                GUILayout.Label(flow.State.ToString());
        }
        GUILayout.EndVertical();
        GUILayout.EndArea();
        GUI.skin.font = originalFont;
    }
}
#endif
