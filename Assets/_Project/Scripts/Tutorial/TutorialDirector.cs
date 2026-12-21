using System.Collections;
using FreezeOrThrow.Core;
using FreezeOrThrow.Networking;
using FreezeOrThrow.UI;
using FreezeOrThrow.Visuals;
using TMPro;
using Unity.Netcode;
using Unity.Netcode.Components;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UI;

namespace FreezeOrThrow.Tutorial
{
    // Guides the player through the controls, one step at a time, in the solo tutorial (see TutorialSession).
    // A panel at the top of the screen says what to do; the next step comes as soon as the player has done it.
    // A "Quit tutorial" button is always there, and an end screen takes the player back to the menu.
    //
    // The tutorial is a host on its own, so everything (players, snowballs, the dummy) is checked right here.
    // It builds its own canvas, like the scarf cooldown donut, so the game scene needs nothing for it.
    public class TutorialDirector : MonoBehaviour
    {
        enum Step { Move, Create, Roll, GrabDrop, Throw, Swing, Steal, Snowman, Water, Done }

        const float MoveDistance = 4f;              // step 1: metres to walk
        const float RolledSize = 1.8f;              // step 3: size to reach (snowballs start at 1, are full at 5)
        const float CelebrationTime = 1.1f;         // "Nice!" between two steps
        const float DummyBallRestoreDelay = 2f;     // step 7: a ball the dummy lost comes back after this
        const float DummyMaxDistance = 9f;          // step 7: further than this, the dummy comes back near the player
        static readonly float[] DummyDistances = { 6f, 5f, 7f, 4f };
        static readonly float[] PoleDistances = { 5f, 6f, 4f, 7f };
        const float PoleDryRadius = 8f;             // step 6: swinging around the pole stays over the snow
        const float PopInTime = 0.45f;
        static readonly Color DummyColour = new Color(0.86f, 0.87f, 0.9f);

        static readonly Color DarkBrown = new Color32(0x4A, 0x2B, 0x1B, 0xFF);
        static readonly Color SoftBrown = new Color32(0x8A, 0x6A, 0x50, 0xFF);
        static readonly Color Cream = new Color32(0xFF, 0xF4, 0xE2, 0xFF);
        const string KeyColour = "#C9463D";
        const string NiceColour = "#3F8A4E";

        TutorialLibrary _library;
        PlayerMovement _player;
        HookShot _hook;
        PlayerInputHandler _input;

        Step _step = Step.Move;
        bool _celebrating;

        // Per step.
        Vector3 _lastPlayerPosition;
        float _walked;
        bool _sawEmptyHands;
        bool _thrown;
        bool _sawSwing;
        bool _builtSnowman;

        // Step 6: the pole. Step 7: the dummy holding a snowball.
        GameObject _pole;
        PlayerMovement _dummy;
        Snowball _dummyBall;
        float _dummyBallLostTime = -1f;

        // Keys as printed on this keyboard (Z/Q/S/D on AZERTY).
        string _moveKeys, _createKey, _grabKey;

        // UI.
        RectTransform _panel;
        TMP_Text _counterText, _titleText, _hintText;
        GameObject _gotItButton;
        GameObject _quitDialog;
        GameObject _endScreen;

        void Awake()
        {
            _library = Resources.Load<TutorialLibrary>(TutorialLibrary.ResourceName);
            if (_library == null) Debug.LogWarning($"No {TutorialLibrary.ResourceName} in a Resources folder: the tutorial looks plain and has no dummy.");
            ReadKeys();
            BuildUi();
        }

        void OnEnable()
        {
            Snowball.OnThrown += HandleThrown;
            SnowmanBuilder.OnSnowmanBuilt += HandleSnowmanBuilt;
        }

        void OnDisable()
        {
            Snowball.OnThrown -= HandleThrown;
            SnowmanBuilder.OnSnowmanBuilt -= HandleSnowmanBuilt;
        }

        IEnumerator Start()
        {
            HideMatchHud();

            // Wait for our player to appear on the map.
            while (!FindLocalPlayer()) yield return null;
            BeginStep(Step.Move);
        }

        bool FindLocalPlayer()
        {
            NetworkManager networkManager = NetworkManager.Singleton;
            NetworkObject playerObject = networkManager != null && networkManager.LocalClient != null ? networkManager.LocalClient.PlayerObject : null;
            if (playerObject == null) return false;

            _player = playerObject.GetComponent<PlayerMovement>();
            _hook = playerObject.GetComponent<HookShot>();
            _input = playerObject.GetComponent<PlayerInputHandler>();
            return _player != null;
        }

        // The tutorial never ends on its own and has no one to beat: no countdown, no scores on screen.
        static void HideMatchHud()
        {
            Hud hud = FindFirstObjectByType<Hud>(FindObjectsInactive.Include);
            if (hud == null) return;

            foreach (string part in new[] { "Timer", "Score tiles" })
            {
                Transform found = hud.transform.Find(part);
                if (found != null) found.gameObject.SetActive(false);
            }
        }

        // --- STEPS ---
        void Update()
        {
            if (_player == null || _celebrating || _step == Step.Done) return;

            if (_step == Step.Steal) KeepDummyBall();
            if (IsStepDone()) StartCoroutine(CompleteStep());
        }

        bool IsStepDone()
        {
            switch (_step)
            {
                case Step.Move:
                    // Only walking counts: not landing after appearing, nor being pushed around.
                    Vector3 delta = _player.transform.position - _lastPlayerPosition;
                    delta.y = 0f;
                    _lastPlayerPosition = _player.transform.position;
                    if (_input != null && _input.standardMoveInput.sqrMagnitude > 0.01f && delta.magnitude < 1f) _walked += delta.magnitude;
                    return _walked >= MoveDistance;

                case Step.Create:
                    return _player.IsHoldingFreshSnowball;

                case Step.Roll:
                    Snowball rolled = _player.HeldSnowball;
                    return _player.IsRollingSnowball && rolled != null && rolled.Size >= RolledSize;

                case Step.GrabDrop:
                    // Let go of the ball, then pick it up (or another one).
                    if (EmptyHanded) _sawEmptyHands = true;
                    return _sawEmptyHands && _player.IsRollingSnowball;

                case Step.Throw:
                    // Hit the dummy (a snowball stuns it). Without a dummy, any throw will do.
                    return _dummy != null ? _dummy.IsStunned : _thrown;

                case Step.Swing:
                    if (_hook == null) return true;
                    if (_hook.IsSwinging) _sawSwing = true;
                    return _sawSwing && !_hook.IsSwinging;

                case Step.Steal:
                    return _dummyBall != null && _player.HeldSnowball == _dummyBall;

                case Step.Snowman:
                    return _builtSnowman;

                default:
                    return false;   // Water: the "Got it!" button
            }
        }

        bool EmptyHanded => !_player.IsRollingSnowball && !_player.IsHoldingFreshSnowball;

        void BeginStep(Step step)
        {
            _step = step;
            _lastPlayerPosition = _player.transform.position;
            _walked = 0f;
            _sawEmptyHands = EmptyHanded;
            _thrown = false;
            _sawSwing = false;
            _builtSnowman = false;

            if (step == Step.Throw) SpawnDummy();
            if (step == Step.Swing) SpawnPole();
            if (step == Step.Steal) ArmDummy();
            if (step == Step.Done)
            {
                ShowEndScreen();
                return;
            }

            ShowStep(step);
        }

        IEnumerator CompleteStep()
        {
            _celebrating = true;
            _gotItButton.SetActive(false);
            _hintText.gameObject.SetActive(false);
            _titleText.text = $"<color={NiceColour}>Nice!</color>";

            for (float elapsed = 0f; elapsed < CelebrationTime; elapsed += Time.deltaTime)
            {
                float pop = elapsed < 0.3f ? Mathf.Sin(elapsed / 0.3f * Mathf.PI) * 0.06f : 0f;
                _panel.localScale = Vector3.one * (1f + pop);
                yield return null;
            }

            _panel.localScale = Vector3.one;
            _celebrating = false;
            BeginStep(_step + 1);
        }

        void HandleThrown(PlayerMovement thrower)
        {
            if (thrower != null && thrower == _player) _thrown = true;
        }

        void HandleSnowmanBuilt(ulong builderClientId)
        {
            if (_player != null && builderClientId == _player.OwnerClientId) _builtSnowman = true;
        }

        // --- TEXTS ---
        void ShowStep(Step step)
        {
            const string click = "<b>left click</b>";
            string title, hint = null;
            switch (step)
            {
                case Step.Move:
                    title = $"Move around with {_moveKeys}.";
                    break;
                case Step.Create:
                    title = $"Press {_createKey} to make a snowball.";
                    break;
                case Step.Roll:
                    title = $"Press {_createKey} again, then roll the ball around to make it bigger.";
                    hint = "The ball grows by picking up snow, leaving bare ground behind: head for places that still have some!";
                    break;
                case Step.GrabDrop:
                    title = $"Press {_grabKey} to put the ball down, then {_grabKey} again to pick it up.";
                    break;
                case Step.Throw:
                    title = $"Make a new snowball with {_createKey}, then {click} to throw it at the dummy.";
                    hint = $"A player hit by a snowball is stunned for a moment!\nHands full? Put your ball down with {_grabKey} first.";
                    break;
                case Step.Swing:
                    title = $"Hold {click} to aim your scarf at the pole, release to latch on. {Capitalised(click)} again to let go.";
                    hint = "Your hands must be empty.";
                    break;
                case Step.Steal:
                    title = $"Hold {click} to aim your scarf at a snowball, release to grab it, even from an opponent's hands!";
                    hint = "Try it on the dummy's ball. Your hands must be empty.";
                    break;
                case Step.Snowman:
                    title = "Build a snowman by putting two full-size snowballs together.";
                    hint = "A full-size ball turns blue. Leave one on the ground and roll the other into it.";
                    break;
                default:
                    title = "Watch out for the water: you'll sink!";
                    hint = "You come back where you started, but the ball you were holding is lost.";
                    break;
            }

            _counterText.text = $"STEP {(int)step + 1} / {(int)Step.Done}";
            _titleText.text = title;
            _hintText.text = hint ?? "";
            _hintText.gameObject.SetActive(hint != null);
            _gotItButton.SetActive(step == Step.Water);
        }

        static string Capitalised(string richText)
        {
            return richText.Replace("<b>left", "<b>Left");
        }

        void ReadKeys()
        {
            var controls = new PlayerControls();
            string up = "W", left = "A", down = "S", right = "D";
            foreach (InputBinding binding in controls.Standard.Move.bindings)
            {
                if (!binding.isPartOfComposite) continue;
                string key = KeyName(binding.effectivePath);
                switch (binding.name)
                {
                    case "up": up = key; break;
                    case "left": left = key; break;
                    case "down": down = key; break;
                    case "right": right = key; break;
                }
            }

            _moveKeys = Key(up + left + down + right);
            _createKey = Key(KeyName(controls.Standard.Create.bindings[0].effectivePath));
            _grabKey = Key(KeyName(controls.Standard.GrabDrop.bindings[0].effectivePath));
            controls.Dispose();
        }

        // The letter printed on the key at this place on the current keyboard ("<Keyboard>/q" is A on AZERTY).
        static string KeyName(string path)
        {
            InputControl control = InputSystem.FindControl(path);
            if (control != null && !string.IsNullOrEmpty(control.displayName)) return control.displayName.ToUpperInvariant();
            int slash = path.LastIndexOf('/');
            return (slash >= 0 ? path.Substring(slash + 1) : path).ToUpperInvariant();
        }

        static string Key(string keys) => $"<color={KeyColour}><b>{keys}</b></color>";

        // --- POLE (step 6) ---
        // Only on the host's screen: fine, the tutorial has no one else.
        void SpawnPole()
        {
            if (_pole != null || _library == null || _library.polePrefab == null) return;

            Vector3 ground = FindOpenSpot(PoleDistances, PoleDryRadius, out _);
            _pole = Instantiate(_library.polePrefab, ground, Quaternion.identity);
            _pole.name = "TutorialPole";
            StartCoroutine(PopIn(_pole.transform));
        }

        static IEnumerator PopIn(Transform target)
        {
            Vector3 fullScale = target.localScale;
            for (float elapsed = 0f; elapsed < PopInTime; elapsed += Time.deltaTime)
            {
                if (target == null) yield break;
                float t = elapsed / PopInTime;
                float overshoot = 1f + 0.25f * Mathf.Sin(t * Mathf.PI);   // grows a bit too big, then settles
                target.localScale = fullScale * (t * overshoot);
                yield return null;
            }

            if (target != null) target.localScale = fullScale;
        }

        // --- DUMMY (steps 5 and 7) ---
        // Step 5: a target to stun with a snowball. Step 7: it holds a snowball to take with the scarf.
        void SpawnDummy()
        {
            if (_dummy != null || _library == null || _library.dummyPrefab == null) return;

            NetworkObject dummyObject = Instantiate(_library.dummyPrefab, DummySpot(out Quaternion rotation), rotation);
            dummyObject.name = "TutorialDummy";
            dummyObject.GetComponent<PlayerInputHandler>().LockInput();
            PlayerColourTint tint = dummyObject.GetComponentInChildren<PlayerColourTint>(true);
            if (tint != null)
            {
                tint.enabled = false;   // keeps its own colour instead of the host's
                tint.SetColour(DummyColour);
            }

            Vector3 position = dummyObject.transform.position;
            dummyObject.Spawn(destroyWithScene: true);

            // A player is moved to its start point when it appears: put the dummy back.
            _dummy = dummyObject.GetComponent<PlayerMovement>();
            MoveDummy(position, rotation);
        }

        // Step 7: the dummy comes back within reach of the scarf if the player went far (swinging), then gets a ball.
        void ArmDummy()
        {
            if (_dummy == null)
            {
                SpawnDummy();
            }
            else if (Vector3.Distance(_dummy.transform.position, _player.transform.position) > DummyMaxDistance)
            {
                Vector3 position = DummySpot(out Quaternion rotation);
                MoveDummy(position, rotation);
            }

            GiveDummyBall(null);
        }

        // Near the player, facing them.
        Vector3 DummySpot(out Quaternion rotation)
        {
            Vector3 position = FindOpenSpot(DummyDistances, 0f, out _) + Vector3.up * 1.2f;
            Vector3 toPlayer = _player.transform.position - position;
            toPlayer.y = 0f;
            rotation = toPlayer.sqrMagnitude > 0.01f ? Quaternion.LookRotation(toPlayer) : Quaternion.identity;
            return position;
        }

        void MoveDummy(Vector3 position, Quaternion rotation)
        {
            if (_dummy.TryGetComponent<NetworkTransform>(out var networkTransform)) networkTransform.Teleport(position, rotation, _dummy.transform.localScale);
            else _dummy.transform.SetPositionAndRotation(position, rotation);
            if (_dummy.TryGetComponent<Rigidbody>(out var body))
            {
                body.position = position;
                body.rotation = rotation;
                body.linearVelocity = Vector3.zero;
            }
        }

        void GiveDummyBall(Snowball ball)
        {
            if (_dummy == null || !_dummy.IsSpawned) return;

            if (ball == null)
            {
                NetworkObject prefab = _player.snowballPrefab;
                if (prefab == null) return;
                Vector3 front = _dummy.transform.position + _dummy.transform.forward * 1.5f + Vector3.up * 0.5f;
                NetworkObject ballObject = Instantiate(prefab, front, Quaternion.identity);
                ballObject.Spawn(destroyWithScene: true);
                ball = ballObject.GetComponent<Snowball>();
            }

            if (ball != null && _dummy.TryGiveSnowballOnServer(ball)) _dummyBall = ball;
            _dummyBallLostTime = -1f;
        }

        // If the dummy's ball gets away (pushed, sunk, melted) without the player taking it, the dummy gets
        // it back, or a new one, after a moment.
        void KeepDummyBall()
        {
            if (_dummy == null) return;
            if (_dummy.HeldSnowball != null)
            {
                _dummyBall = _dummy.HeldSnowball;
                _dummyBallLostTime = -1f;
                return;
            }

            bool ballGone = _dummyBall == null || !_dummyBall.IsSpawned || _dummyBall.IsConsumed;
            bool ballFree = !ballGone && _dummyBall.CanBeGrabbed
                && !(_dummyBall.TryGetComponent<Rigidbody>(out var ballBody) && ballBody.isKinematic);   // kinematic: on the scarf
            if (!ballGone && !ballFree)
            {
                _dummyBallLostTime = -1f;   // flying, or on its way to someone
                return;
            }

            if (_dummyBallLostTime < 0f)
            {
                _dummyBallLostTime = Time.time;
                return;
            }

            if (Time.time - _dummyBallLostTime >= DummyBallRestoreDelay) GiveDummyBall(ballGone ? null : _dummyBall);
        }

        // A point on the ground near the player, within reach of the scarf, on dry ground and in the open.
        // With a dry radius, there must be snow all around it that far too (failing that anywhere, it's dropped).
        Vector3 FindOpenSpot(float[] distances, float dryRadius, out bool found)
        {
            if (dryRadius > 0f && TryFindOpenSpot(distances, dryRadius, out Vector3 roomy))
            {
                found = true;
                return roomy;
            }

            found = TryFindOpenSpot(distances, 0f, out Vector3 spot);
            return spot;
        }

        bool TryFindOpenSpot(float[] distances, float dryRadius, out Vector3 spot)
        {
            Vector3 origin = _player.transform.position;
            Vector3 forward = _player.transform.forward;
            forward.y = 0f;
            forward = forward.sqrMagnitude > 0.01f ? forward.normalized : Vector3.forward;

            int groundLayer = LayerMask.NameToLayer("Ground");
            int blockingMask = LayerMask.GetMask("Obstacle", "GrapplePoint");
            int surfaceMask = blockingMask | (1 << groundLayer);
            WaterZone water = WaterZone.Instance;

            foreach (float distance in distances)
            {
                for (int i = 0; i < 12; i++)
                {
                    // In front first, then further and further round: 0, +30, -30, +60, -60...
                    float angle = (i + 1) / 2 * 30f * (i % 2 == 0 ? 1f : -1f);
                    Vector3 direction = Quaternion.Euler(0f, angle, 0f) * forward;
                    Vector3 candidate = origin + direction * distance;

                    if (!Physics.Raycast(candidate + Vector3.up * 10f, Vector3.down, out RaycastHit hit, 30f, surfaceMask, QueryTriggerInteraction.Ignore)) continue;
                    if (hit.collider.gameObject.layer != groundLayer) continue;

                    Vector3 ground = hit.point;
                    if (water != null && (water.IsWater(ground) || water.IsWater(ground - direction * 1.5f) || water.IsWater(ground + direction * 1.5f))) continue;
                    if (water != null && dryRadius > 0f && !IsDryAround(water, ground, dryRadius)) continue;
                    if (Physics.CheckSphere(ground + Vector3.up * 1f, 1.5f, blockingMask, QueryTriggerInteraction.Ignore)) continue;
                    if (Physics.Linecast(origin + Vector3.up * 0.8f, ground + Vector3.up * 0.8f, blockingMask, QueryTriggerInteraction.Ignore)) continue;

                    spot = ground;
                    return true;
                }
            }

            // Nothing fits: straight ahead, at ground level.
            Vector3 ahead = origin + forward * distances[0];
            spot = Physics.Raycast(ahead + Vector3.up * 10f, Vector3.down, out RaycastHit aheadHit, 30f, surfaceMask, QueryTriggerInteraction.Ignore)
                ? aheadHit.point
                : new Vector3(ahead.x, origin.y - 1f, ahead.z);
            return false;
        }

        static bool IsDryAround(WaterZone water, Vector3 centre, float radius)
        {
            for (int ring = 1; ring <= 2; ring++)
            {
                float distance = radius * ring / 2f;
                for (int i = 0; i < 12; i++)
                {
                    float angle = i * Mathf.PI / 6f;
                    if (water.IsWater(centre + new Vector3(Mathf.Cos(angle), 0f, Mathf.Sin(angle)) * distance)) return false;
                }
            }

            return true;
        }

        // --- UI ---
        void BuildUi()
        {
            var canvas = gameObject.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            canvas.sortingOrder = 20;
            var scaler = gameObject.AddComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;   // same scaling as the rest of the UI
            scaler.referenceResolution = new Vector2(1512f, 982f);
            scaler.matchWidthOrHeight = 1f;
            gameObject.AddComponent<GraphicRaycaster>();


            BuildStepPanel();
            BuildQuitButton();
            _quitDialog = BuildQuitDialog();
            _endScreen = BuildEndScreen();
        }

        // Escape opens (or closes) the "leave the tutorial?" question, like the small red button.
        void LateUpdate()
        {
            if (_endScreen.activeSelf) return;
            Keyboard keyboard = Keyboard.current;
            if (keyboard != null && keyboard.escapeKey.wasPressedThisFrame) _quitDialog.SetActive(!_quitDialog.activeSelf);
        }

        // Top middle, where the match timer usually is.
        void BuildStepPanel()
        {
            _panel = NewRect("StepPanel", transform);
            _panel.anchorMin = _panel.anchorMax = new Vector2(0.5f, 1f);
            _panel.pivot = new Vector2(0.5f, 1f);
            _panel.anchoredPosition = new Vector2(0f, -40f);
            _panel.sizeDelta = new Vector2(720f, 0f);
            AddPanelImage(_panel);
            AddColumnLayout(_panel, new RectOffset(44, 44, 30, 30), 4f);

            _counterText = NewText("Counter", _panel, 18f, SoftBrown, BodyFont);
            _titleText = NewText("Instruction", _panel, 32f, DarkBrown, TitleFont);
            _titleText.lineSpacing = -12f;
            _hintText = NewText("Hint", _panel, 22f, SoftBrown, BodyFont);

            RectTransform buttonRow = NewButtonRow("GotItRow", _panel, 76f);
            Button gotIt = NewButton("GotItButton", buttonRow, "Got it!", new Vector2(240f, 68f), _library?.greenButton, null);
            gotIt.onClick.AddListener(() =>
            {
                if (_step == Step.Water && !_celebrating) StartCoroutine(CompleteStep());
            });
            _gotItButton = buttonRow.gameObject;
            _gotItButton.SetActive(false);

            _counterText.text = "";
            _titleText.text = "Getting ready...";
            _hintText.gameObject.SetActive(false);
        }

        // A small red door-and-arrow button, top right (the scarf donut is top left). It asks first.
        void BuildQuitButton()
        {
            Button quit = NewButton("QuitTutorialButton", transform, null, new Vector2(72f, 64f), _library?.redButton, _library != null ? _library.exitIcon : null);
            var rect = (RectTransform)quit.transform;
            rect.anchorMin = rect.anchorMax = new Vector2(1f, 1f);
            rect.pivot = new Vector2(1f, 1f);
            rect.anchoredPosition = new Vector2(-44f, -36f);   // leaves room for the art's shadow
            quit.onClick.AddListener(() => _quitDialog.SetActive(true));
        }

        GameObject BuildQuitDialog()
        {
            RectTransform actions = BuildDialog("QuitDialog", "Leave the tutorial?", "You can come back to it anytime from the menu.", out GameObject screen);
            Button stay = NewButton("StayButton", actions, "Stay", new Vector2(220f, 76f), _library?.woodButton, _library != null ? _library.backIcon : null);
            stay.onClick.AddListener(() => screen.SetActive(false));
            Button leave = NewButton("LeaveTutorialButton", actions, "Leave", new Vector2(240f, 76f), _library?.redButton, _library != null ? _library.exitIcon : null);
            leave.onClick.AddListener(SessionLauncher.Leave);
            screen.SetActive(false);
            return screen;
        }

        GameObject BuildEndScreen()
        {
            RectTransform actions = BuildDialog("EndScreen", "Tutorial complete!", "You know all the moves. Time for a real match!", out GameObject screen);
            Button back = NewButton("BackToHomeButton", actions, "Back to menu", new Vector2(300f, 76f), _library?.greenButton, null);
            back.onClick.AddListener(SessionLauncher.Leave);
            screen.SetActive(false);
            return screen;
        }

        void ShowEndScreen()
        {
            _panel.gameObject.SetActive(false);
            _quitDialog.SetActive(false);
            _endScreen.SetActive(true);
        }

        // A darkened screen with a cream dialog in the middle (like the menu's "Leaving the cabin?").
        // Returns the row to put the dialog's buttons in.
        RectTransform BuildDialog(string name, string title, string body, out GameObject screen)
        {
            RectTransform backdrop = NewRect(name, transform);
            Stretch(backdrop);
            backdrop.gameObject.AddComponent<Image>().color = new Color(0.102f, 0.055f, 0.031f, 0.8f);   // also blocks clicks behind

            RectTransform dialog = NewRect("Dialog", backdrop);
            dialog.anchorMin = dialog.anchorMax = new Vector2(0.5f, 0.5f);
            dialog.sizeDelta = new Vector2(640f, 0f);
            AddPanelImage(dialog);
            AddColumnLayout(dialog, new RectOffset(58, 58, 54, 50), 18f);   // as the menu's "Leaving the cabin?"

            NewText("Title", dialog, 48f, DarkBrown, TitleFont).text = title;
            NewText("Body", dialog, 24f, SoftBrown, BodyFont).text = body;

            RectTransform actions = NewButtonRow("Actions", dialog, 84f);
            var row = actions.gameObject.AddComponent<HorizontalLayoutGroup>();
            row.spacing = 20f;
            row.childAlignment = TextAnchor.MiddleCenter;
            row.childControlWidth = false;
            row.childControlHeight = false;
            row.childForceExpandWidth = false;
            row.childForceExpandHeight = false;

            screen = backdrop.gameObject;
            return actions;
        }

        TMP_FontAsset TitleFont => _library != null ? _library.titleFont : null;
        TMP_FontAsset BodyFont => _library != null ? _library.bodyFont : null;

        void AddPanelImage(RectTransform rect)
        {
            if (_library != null && _library.panelSprite != null)
            {
                AddArt(rect, _library.panelSprite, _library.panelArtPadding, _library.panelArtDrop);
            }
            else
            {
                rect.gameObject.AddComponent<Image>().color = Cream;
            }
        }

        // The art of a panel or button, drawn bigger than it to make room for the art's shadow, behind its content.
        static Image AddArt(RectTransform owner, Sprite sprite, Vector2 padding, float drop)
        {
            RectTransform art = NewRect("Art", owner);
            art.SetAsFirstSibling();
            Stretch(art);
            art.sizeDelta = padding;
            art.anchoredPosition = new Vector2(0f, -drop);
            art.gameObject.AddComponent<LayoutElement>().ignoreLayout = true;

            var image = art.gameObject.AddComponent<Image>();
            image.sprite = sprite;
            image.type = Image.Type.Sliced;
            return image;
        }

        static void AddColumnLayout(RectTransform rect, RectOffset padding, float spacing)
        {
            var layout = rect.gameObject.AddComponent<VerticalLayoutGroup>();
            layout.padding = padding;
            layout.spacing = spacing;
            layout.childAlignment = TextAnchor.UpperCenter;
            layout.childControlWidth = true;
            layout.childControlHeight = true;
            layout.childForceExpandWidth = true;
            layout.childForceExpandHeight = false;
            rect.gameObject.AddComponent<ContentSizeFitter>().verticalFit = ContentSizeFitter.FitMode.PreferredSize;
        }

        static RectTransform NewButtonRow(string name, Transform parent, float height)
        {
            RectTransform row = NewRect(name, parent);
            row.gameObject.AddComponent<LayoutElement>().preferredHeight = height;
            return row;
        }

        // A button in the menus' style: its art (with hover and pressed looks), then an icon and/or a label.
        Button NewButton(string name, Transform parent, string label, Vector2 size, TutorialLibrary.ButtonLook look, Sprite icon)
        {
            RectTransform rect = NewRect(name, parent);
            rect.anchorMin = rect.anchorMax = new Vector2(0.5f, 0.5f);
            rect.sizeDelta = size;

            var button = rect.gameObject.AddComponent<Button>();
            if (look != null && look.normal != null)
            {
                button.targetGraphic = AddArt(rect, look.normal, look.artPadding, look.artDrop);
                button.transition = Selectable.Transition.SpriteSwap;
                button.spriteState = new SpriteState { highlightedSprite = look.hover, pressedSprite = look.pressed };
            }
            else
            {
                var image = rect.gameObject.AddComponent<Image>();
                image.color = new Color32(0x8A, 0x5A, 0x3A, 0xFF);
                button.targetGraphic = image;
            }

            RectTransform content = NewRect("Content", rect);
            Stretch(content);
            var row = content.gameObject.AddComponent<HorizontalLayoutGroup>();
            row.spacing = 10f;
            row.childAlignment = TextAnchor.MiddleCenter;
            row.childControlWidth = true;
            row.childControlHeight = true;
            row.childForceExpandWidth = false;
            row.childForceExpandHeight = false;

            if (icon != null)
            {
                RectTransform iconRect = NewRect("Icon", content);
                var iconImage = iconRect.gameObject.AddComponent<Image>();
                iconImage.sprite = icon;
                iconImage.preserveAspect = true;
                iconImage.raycastTarget = false;
                float iconSize = label == null ? size.y * 0.5f : size.y * 0.38f;
                var iconLayout = iconRect.gameObject.AddComponent<LayoutElement>();
                iconLayout.preferredWidth = iconSize;
                iconLayout.preferredHeight = iconSize;
            }

            if (label != null)
            {
                TMP_Text text = NewText("Label", content, size.y * 0.42f, Cream, TitleFont);
                if (look != null && look.labelMaterial != null) text.fontSharedMaterial = look.labelMaterial;
                text.textWrappingMode = TextWrappingModes.NoWrap;
                text.text = label;
            }

            return button;
        }

        static TMP_Text NewText(string name, Transform parent, float size, Color colour, TMP_FontAsset font)
        {
            RectTransform rect = NewRect(name, parent);
            var text = rect.gameObject.AddComponent<TextMeshProUGUI>();
            if (font != null) text.font = font;
            text.fontSize = size;
            text.color = colour;
            text.alignment = TextAlignmentOptions.Center;
            text.textWrappingMode = TextWrappingModes.Normal;
            text.raycastTarget = false;
            return text;
        }

        static RectTransform NewRect(string name, Transform parent)
        {
            var rect = new GameObject(name, typeof(RectTransform)).GetComponent<RectTransform>();
            rect.SetParent(parent, false);
            return rect;
        }

        static void Stretch(RectTransform rect)
        {
            rect.anchorMin = Vector2.zero;
            rect.anchorMax = Vector2.one;
            rect.offsetMin = Vector2.zero;
            rect.offsetMax = Vector2.zero;
        }
    }
}
