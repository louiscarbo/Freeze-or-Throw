using System;
using Unity.Netcode;
using UnityEngine;
using FreezeOrThrow.Core;
using FreezeOrThrow.UI;

// Grappling hook: the player's scarf shoots out to grab things.
// Hold the Hook button to aim with the reticle, release to fire. Only with empty hands, once per cooldown.
//
// Network: the owner asks the host to fire; the host checks the rules, finds where the scarf stops and
// stores the whole shot in one synced value. Every machine draws the scarf from that value and the
// shared server clock, so it looks the same everywhere without streaming its position.
//
// What the scarf does:
// - Nothing in the way: it flies to the aimed point (at most max range) and comes back.
// - An obstacle in the way: it stops there and comes back.
// - A grapple pole (GrapplePoint layer) on or near the line: it latches onto the pole's AnchorPoint and
//   the player swings around the pole, speeding up. Clicking again lets go and slings the player out
//   along the swing. The cooldown starts when the player lets go. While swinging the player passes
//   through obstacles and poles (not the ground), until clear of them after letting go, and keeps the
//   height they latched on at, so swinging out over the edge doesn't fall (letting go there does).
// - A snowball another player holds (rolling or fresh) on or near the line: when the scarf reaches it,
//   the holder drops it, the scarf drags it back (through obstacles) and the shooter ends up rolling it,
//   whatever its size. Touching only the player steals nothing. If the ball has moved away by the time
//   the scarf arrives, it misses. If the shooter's hands are full when it arrives, the ball is left there.
// - A snowball left lying around (nobody holds it, not flying from a throw): fetched the same way.
// Knocking players back comes in a next step.
//
// Visual: a knit ribbon leaves the ScarfAnchor (where the tail joins the scarf wrap), with a copy of the
// scarf tail riding at its tip. The real tail is hidden while the scarf is out. The ribbon uses the
// scarf's own material and colour, and the knit repeats along it instead of stretching.
//
// The swing physics come from Onur's GrappleHook (pole sling), moved here onto the Input System and the
// scarf shot.
[DefaultExecutionOrder(1000)] // draw after the visual animator has moved the scarf for this frame
[RequireComponent(typeof(PlayerMovement), typeof(PlayerInputHandler), typeof(PlayerAimController))]
public class HookShot : NetworkBehaviour
{
    [Header("Shot")]
    [SerializeField] float maxRange = 12f;
    [SerializeField] float minRange = 1.5f;            // clicking on yourself still throws the scarf a little
    [SerializeField] float hookSpeed = 30f;            // metres per second, out and back
    [SerializeField] float cooldown = 7f;              // seconds between two shots (from letting go, for a pole)
    [SerializeField] LayerMask stopLayers = ~0;        // what the scarf stops on (the shooter is always ignored)
    [SerializeField] float maxOriginMismatch = 2f;     // how far the owner's origin may be from the host's view

    [Header("Poles")]
    [SerializeField] LayerMask poleLayers = 1 << 6;    // GrapplePoint
    [SerializeField] float poleForgiveness = 0.6f;     // a shot passing this close to a pole still latches on

    [Header("Stealing")]
    [SerializeField] float ballForgiveness = 0.5f;     // a shot passing this close to a ball still grabs it
    [SerializeField] float stealMissDistance = 1f;     // how far the ball may move while the scarf flies to it

    [Header("Swing (from Onur's GrappleHook)")]
    [SerializeField] float targetOrbitSpeed = 16f;     // peak swing speed, metres per second
    [SerializeField] float orbitAcceleration = 38f;    // how quickly the swing speeds up
    [SerializeField] float radiusPullSpeed = 6f;       // how quickly the scarf settles to a comfortable radius
    [SerializeField] float minOrbitRadius = 2.8f;
    [SerializeField] float releaseBoostMultiplier = 1.35f;
    [SerializeField] float tutorialReleaseScale = 0.5f; // in the tutorial, letting go throws the player at this
                                                       // fraction of the speed (half the speed: about a quarter as far)
    [SerializeField] float maxSwingTime = 4f;          // let go automatically after this long
    [SerializeField] LayerMask swingPassThroughLayers = (1 << 8) | (1 << 6); // Obstacle + GrapplePoint: no
                                                       // collisions while swinging (they launched the player into the air)

    [Header("Scarf")]
    [SerializeField] Transform scarfAnchor;            // PlayerVisual/ScarfAnchor
    [SerializeField] MeshRenderer scarfTail;           // PlayerVisual/ScarfTail, hidden while the scarf is out
    [SerializeField] Vector3 fallbackOriginOffset = new Vector3(0f, 0.3f, 0f); // if no anchor is set

    [Header("HUD")]
    [SerializeField] Sprite cooldownIcon;              // shown in the middle of the cooldown donut (top left)

    [Header("Walk animation")]
    [SerializeField] float walkSpeedLimit = 7f;        // after letting go, the walk animation stays paused until
                                                       // the player slows below this (metres per second)
    [SerializeField] float maxPauseAfterLetGo = 1.5f;  // ...or for at most this long

    [Header("Ribbon")]
    [SerializeField] float ribbonWidth = 0.2f;
    [SerializeField] float knitTileLength = 0.15f;     // metres of ribbon per repeat of the knit texture
    [SerializeField, Min(2)] int ribbonPoints = 20;
    [SerializeField] float waveAmplitude = 0.3f;       // sideways flutter, at its widest
    [SerializeField] float waveCount = 2f;             // waves along the ribbon
    [SerializeField] float waveSpeed = 14f;            // how fast the waves travel

    const double NotReleased = double.MaxValue;

    // One shot, decided by the host. Times are on the server clock.
    struct ShotState : INetworkSerializable, IEquatable<ShotState>
    {
        public double FireTime;
        public Vector3 Origin;
        public Vector3 Target;        // where the tip goes: the aimed/blocked point, or the pole's anchor
        public bool OnPole;
        public double ReleaseTime;    // pole shots only: when the player let go (NotReleased until then)

        public void NetworkSerialize<T>(BufferSerializer<T> serializer) where T : IReaderWriter
        {
            serializer.SerializeValue(ref FireTime);
            serializer.SerializeValue(ref Origin);
            serializer.SerializeValue(ref Target);
            serializer.SerializeValue(ref OnPole);
            serializer.SerializeValue(ref ReleaseTime);
        }

        public bool Equals(ShotState other) =>
            FireTime.Equals(other.FireTime) && Origin == other.Origin && Target == other.Target &&
            OnPole == other.OnPole && ReleaseTime.Equals(other.ReleaseTime);
    }

    readonly NetworkVariable<ShotState> _shot = new NetworkVariable<ShotState>(
        new ShotState { FireTime = double.MinValue / 2, ReleaseTime = double.MinValue / 2 },
        NetworkVariableReadPermission.Everyone,
        NetworkVariableWritePermission.Server);

    // The stolen ball while the scarf drags it back, so every machine draws the scarf holding it.
    readonly NetworkVariable<NetworkObjectReference> _reeledBall = new NetworkVariable<NetworkObjectReference>(
        default,
        NetworkVariableReadPermission.Everyone,
        NetworkVariableWritePermission.Server);

    // Steal state, host only.
    Snowball _stealTarget;              // the ball the scarf is flying to
    PlayerMovement _stealVictim;        // who held it when the shot was fired (null for a ball lying around)
    Snowball _reelBall;                 // the ball being dragged back
    Rigidbody _reelBody;
    bool _reelBodyWasKinematic;
    Vector3 _reelFrom;
    Collider _restoreCollisionWith;     // every machine: a dragged ball the shooter should touch again once apart

    PlayerMovement _movement;
    PlayerDrowning _drowning;
    PlayerInputHandler _inputHandler;
    PlayerAimController _aimController;
    Rigidbody _rb;
    bool _aiming;
    readonly RaycastHit[] _hits = new RaycastHit[16];

    // Swing state, owner only.
    bool _swinging;
    double _letGoOfShot = double.NaN;   // FireTime of the pole shot the owner already let go of
    float _swingStartTime;
    float _ropeLength;
    float _angleRad;
    float _angularSpeed;
    int _orbitDirection = 1;            // +1 clockwise, -1 counter-clockwise, from the approach side
    float _swingY;                      // height held during the swing, so swinging over the edge doesn't fall
    bool _gravityBeforeSwing = true;
    bool _passingThrough;               // obstacle collisions are off (during the swing, and until clear of them)
    LayerMask _excludedBeforeSwing;
    Collider _bodyCollider;

    // Visual.
    FreezeOrThrow.Visuals.PlayerVisualAnimator _walkAnimator;  // waddles faster the faster the player goes
    Vector3 _lastVisualPosition;
    double _walkResumedForShot = double.NaN;  // FireTime of the shot after which the walk animation came back
    double _latchSoundForShot = double.NaN;   // FireTime of the pole shot whose latch sound already played
    LineRenderer _ribbon;
    Transform _tip;
    MeshRenderer _tipRenderer;
    float _tailLength;
    MaterialPropertyBlock _colourBlock;
    Vector3[] _points;
    bool _scarfOut;
    HookCooldownDisplay _cooldownDisplay;   // owner only

    MatchState _matchState;

    double Now => NetworkManager != null ? NetworkManager.ServerTime.Time : 0d;
    bool HandsFree => !_movement.IsRollingSnowball && !_movement.IsHoldingFreshSnowball;
    Vector3 Origin => scarfAnchor != null ? scarfAnchor.position : transform.position + fallbackOriginOffset;
    float TravelTime(ShotState shot) => Mathf.Max(0.01f, Vector3.Distance(shot.Origin, shot.Target) / hookSpeed);

    // When the scarf starts coming back: right after reaching its target, or when the player lets go of a pole.
    double ReturnStart(ShotState shot) => shot.OnPole ? shot.ReleaseTime : shot.FireTime + TravelTime(shot);

        private bool IsMatchLocked => (_matchState != null && !_matchState.IsPlaying) || InGamePauseMenu.IsOpen;

    // The player swings while a pole shot has arrived and hasn't been let go yet. PlayerMovement yields to it.
    public bool IsSwinging => _swinging;

    public float Cooldown => cooldown;

    // No cooldown in the tutorial: the player should be able to try again right away.
    static bool InTutorial => FreezeOrThrow.Tutorial.TutorialSession.IsActive;

    // Seconds until the next shot; the full cooldown while hanging from a pole (it starts on letting go).
    public float CooldownRemaining
    {
        get
        {
            if (InTutorial) return 0f;
            ShotState shot = _shot.Value;
            double cooldownStart = shot.OnPole ? shot.ReleaseTime : shot.FireTime;
            if (cooldownStart == NotReleased) return cooldown;
            return Mathf.Max(0f, (float)(cooldownStart + cooldown - Now));
        }
    }

    public bool CanFire => IsSpawned && !IsMatchLocked && HandsFree && !Drowning && !_movement.IsStunned && CooldownRemaining <= 0f;

    bool Drowning => _drowning != null && _drowning.IsDrowning;


    void Awake()
    {
        _movement = GetComponent<PlayerMovement>();
        _drowning = GetComponent<PlayerDrowning>();
        _inputHandler = GetComponent<PlayerInputHandler>();
        _aimController = GetComponent<PlayerAimController>();
        _rb = GetComponent<Rigidbody>();
        _bodyCollider = GetComponent<Collider>();
        _walkAnimator = GetComponentInChildren<FreezeOrThrow.Visuals.PlayerVisualAnimator>(true);
        _lastVisualPosition = transform.position;
        _colourBlock = new MaterialPropertyBlock();
        _points = new Vector3[ribbonPoints];
        CreateRibbon();
        CreateTip();
    }

    public override void OnNetworkSpawn()
    {
        _matchState = FindFirstObjectByType<MatchState>();

        if (IsOwner)
        {
            _inputHandler.OnHookPressed += HandleHookPressed;
            _inputHandler.OnHookReleased += HandleHookReleased;
            // Only for the player at this keyboard (not the tutorial dummy, also owned by the host),
            // and not in the tutorial, which has no cooldown.
            if (IsLocalPlayer && !InTutorial) _cooldownDisplay = HookCooldownDisplay.Create(this, cooldownIcon);
            UpdateCooldownDisplayVisibility();
        }
        _reeledBall.OnValueChanged += OnReeledBallChanged;
    }

    public override void OnNetworkDespawn()
    {
        if (IsOwner)
        {
            _inputHandler.OnHookPressed -= HandleHookPressed;
            _inputHandler.OnHookReleased -= HandleHookReleased;
            if (_cooldownDisplay != null) Destroy(_cooldownDisplay.gameObject);
        }
        _reeledBall.OnValueChanged -= OnReeledBallChanged;
        if (IsServer) EndReel(giveToShooter: false);
        StopSwing();
        SetPassThrough(false);
        SetScarfOut(false);
        SetWalkAnimation(true);
    }

    // Every machine (the owner simulates their own body): the ball being dragged never touches the shooter.
    // Otherwise, arriving next to them, the dragged ball (which ignores physics) shoves them hard, before
    // the owner hears that they now hold it (PlayerMovement then ignores it).
    void OnReeledBallChanged(NetworkObjectReference previous, NetworkObjectReference current)
    {
        if (_bodyCollider == null) return;

        // Touching again only later, once it's clear the shooter isn't holding it and they're apart.
        if (previous.TryGet(out NetworkObject oldBall) && oldBall.TryGetComponent<Collider>(out var oldCollider))
        {
            _restoreCollisionWith = oldCollider;
        }

        if (current.TryGet(out NetworkObject newBall) && newBall.TryGetComponent<Collider>(out var newCollider))
        {
            if (_restoreCollisionWith == newCollider) _restoreCollisionWith = null;
            Physics.IgnoreCollision(_bodyCollider, newCollider, true);
        }

        // The scarf caught a ball (stolen or lying around).
        if (current.TryGet(out NetworkObject _)) FreezeOrThrow.Audio.GameplaySfx.PlayScarfLatch();
    }

    // After a drag: in the shooter's hands, PlayerMovement keeps ignoring it (and restores it when dropped).
    // Otherwise (hands were full), the shooter and the ball touch again once they no longer overlap.
    void RestoreCollisionWhenClear()
    {
        if (_restoreCollisionWith == null) return;
        if (_bodyCollider == null || !_restoreCollisionWith.gameObject.activeInHierarchy)
        {
            _restoreCollisionWith = null;
            return;
        }

        Snowball held = _movement.HeldSnowball;
        if (held != null && held.gameObject == _restoreCollisionWith.gameObject)
        {
            _restoreCollisionWith = null;
            return;
        }

        Bounds ballBounds = _restoreCollisionWith.bounds;
        ballBounds.Expand(0.2f);
        if (ballBounds.Intersects(_bodyCollider.bounds)) return;

        Physics.IgnoreCollision(_bodyCollider, _restoreCollisionWith, false);
        _restoreCollisionWith = null;
    }

    // --- OWNER INPUT ---
    void HandleHookPressed()
    {
        // Second click while swinging: let go of the pole.
        if (_swinging)
        {
            LetGo();
            return;
        }

        if (!CanFire) return;

        _aiming = true;
        _aimController.BeginAiming(maxRange);
    }

    void HandleHookReleased()
    {
        if (!_aiming) return;
        _aiming = false;

        // Picking up or creating a ball while aiming cancels the shot. PlayerMovement then owns the reticle.
        if (!HandsFree) return;

        // Aim at the reticle: direction and distance from the scarf to the point under it (already clamped to max range).
        Vector3 origin = Origin;
        Vector3 toTarget = _aimController.AimPoint - origin;
        toTarget.y = 0f;
        _aimController.StopAiming();

        if (CanFire)
        {
            FireRpc(origin, toTarget.normalized, toTarget.magnitude);
        }
    }

    // --- OWNER SWING ---
    void FixedUpdate()
    {
        if (!IsSpawned) return;
        RestoreCollisionWhenClear();
        if (IsServer) ServerFixedUpdate();
        if (!IsOwner) return;
        
        if (IsMatchLocked)
        {
            if (_aiming)
            {
                _aiming = false;
                _aimController.StopAiming();
            }
            if (_swinging)
            {
                LetGo();
            }
            return;
        }

        // Stunned (hit by a thrown snowball) while aiming: the shot is cancelled.
        if (_aiming && _movement.IsStunned)
        {
            _aiming = false;
            _aimController.StopAiming();
        }

        ShotState shot = _shot.Value;
        bool attached = shot.OnPole && shot.ReleaseTime == NotReleased &&
                        Now >= shot.FireTime + TravelTime(shot) && !shot.FireTime.Equals(_letGoOfShot);

        if (attached && !_swinging) StartSwing(shot.Target);
        if (!attached)
        {
            StopSwing();

            // Collisions come back only once the player is out of every obstacle; turning them back on
            // inside a tree would make the physics shove the player out violently.
            if (_passingThrough && !IsInsidePassThroughLayers()) SetPassThrough(false);
            return;
        }

        // Let go after a while, if the player somehow ends up holding a ball, or if they get stunned.
        if (Time.time - _swingStartTime >= maxSwingTime || !HandsFree || _movement.IsStunned)
        {
            LetGo();
            return;
        }

        Swing(shot.Target);
    }

    void StartSwing(Vector3 anchor)
    {
        _swinging = true;
        _swingStartTime = Time.time;
        SetPassThrough(true);

        // Keep the height the player had when latching on: no falling while swinging, even over the edge.
        _swingY = _rb.position.y;
        _gravityBeforeSwing = _rb.useGravity;
        _rb.useGravity = false;

        Vector3 offsetFromPole = _rb.position - anchor;
        offsetFromPole.y = 0f;
        _ropeLength = Mathf.Max(minOrbitRadius, offsetFromPole.magnitude);
        _angleRad = Mathf.Atan2(offsetFromPole.z, offsetFromPole.x);

        // Swing clockwise or counter-clockwise depending on which side the player approaches from.
        Vector3 toPole = (-offsetFromPole).normalized;
        Vector3 moveDir = new Vector3(_rb.linearVelocity.x, 0f, _rb.linearVelocity.z);
        moveDir = moveDir.sqrMagnitude < 0.05f ? new Vector3(transform.forward.x, 0f, transform.forward.z).normalized : moveDir.normalized;
        _orbitDirection = Vector3.Cross(moveDir, toPole).y >= 0f ? 1 : -1;

        // Start from the player's current speed so the swing picks up smoothly.
        float entrySpeed = Mathf.Clamp(_rb.linearVelocity.magnitude, targetOrbitSpeed * 0.45f, targetOrbitSpeed);
        _angularSpeed = entrySpeed / _ropeLength;
    }

    void Swing(Vector3 anchor)
    {
        // Speed up towards the target swing speed.
        float targetAngularSpeed = targetOrbitSpeed / Mathf.Max(0.5f, _ropeLength);
        float angularAcceleration = orbitAcceleration / Mathf.Max(0.5f, _ropeLength);
        _angularSpeed = Mathf.MoveTowards(_angularSpeed, targetAngularSpeed, angularAcceleration * Time.fixedDeltaTime);
        _angleRad -= _orbitDirection * _angularSpeed * Time.fixedDeltaTime;

        // Settle long scarves to a comfortable radius.
        float idealRadius = Mathf.Clamp(_ropeLength, minOrbitRadius, maxRange * 0.65f);
        _ropeLength = Mathf.MoveTowards(_ropeLength, idealRadius, radiusPullSpeed * Time.fixedDeltaTime);

        Vector3 nextPos = new Vector3(
            anchor.x + Mathf.Cos(_angleRad) * _ropeLength,
            _rb.position.y,
            anchor.z + Mathf.Sin(_angleRad) * _ropeLength);

        // Move by velocity only: the velocity that reaches the next point on the circle in one physics step.
        // (Teleporting with MovePosition while also setting a velocity made the player jump back and forth
        // every step, and broke the Rigidbody's interpolation between frames.)
        Vector3 moveDelta = nextPos - _rb.position;
        moveDelta.y = 0f;
        // Capped, so being blocked by an obstacle (or starting off the circle) never turns into a huge jump.
        Vector3 stepVelocity = Vector3.ClampMagnitude(moveDelta / Time.fixedDeltaTime, targetOrbitSpeed * 2f);
        // Hold the latch-on height: no falling over the edge, and nothing can launch the player upwards.
        float verticalSpeed = Mathf.Clamp((_swingY - _rb.position.y) / Time.fixedDeltaTime, -4f, 4f);
        _rb.linearVelocity = new Vector3(stepVelocity.x, verticalSpeed, stepVelocity.z);

        if (moveDelta.sqrMagnitude > 0.0001f)
        {
            _rb.MoveRotation(Quaternion.Slerp(_rb.rotation, Quaternion.LookRotation(moveDelta.normalized), 18f * Time.fixedDeltaTime));
        }
    }

    // Sling the player out along the swing, then tell the host so the scarf reels in and the cooldown starts.
    void LetGo()
    {
        if (!_swinging) return;
        StopSwing();
        _letGoOfShot = _shot.Value.FireTime;

        Vector3 radialOut = new Vector3(Mathf.Cos(_angleRad), 0f, Mathf.Sin(_angleRad));
        Vector3 clockwiseTangent = new Vector3(radialOut.z, 0f, -radialOut.x);
        Vector3 launchDir = (clockwiseTangent * _orbitDirection).normalized;
        float launchSpeed = Mathf.Max(targetOrbitSpeed, _angularSpeed * _ropeLength) * releaseBoostMultiplier;
        if (InTutorial) launchSpeed *= tutorialReleaseScale;   // the small island has nothing to stop the player
        _rb.linearVelocity = new Vector3(launchDir.x * launchSpeed, Mathf.Min(_rb.linearVelocity.y, 0f), launchDir.z * launchSpeed);

        LetGoRpc();
    }

    // End the swing and give gravity back, however it ends. Over the void, the player then falls.
    void StopSwing()
    {
        if (!_swinging) return;
        _swinging = false;
        _rb.useGravity = _gravityBeforeSwing;
    }

    void SetPassThrough(bool passThrough)
    {
        if (_passingThrough == passThrough) return;
        _passingThrough = passThrough;

        if (passThrough)
        {
            _excludedBeforeSwing = _rb.excludeLayers;
            _rb.excludeLayers = _excludedBeforeSwing | swingPassThroughLayers;
        }
        else
        {
            _rb.excludeLayers = _excludedBeforeSwing;
        }
    }

    bool IsInsidePassThroughLayers()
    {
        if (_bodyCollider == null) return false;
        Bounds bounds = _bodyCollider.bounds;
        return Physics.CheckBox(bounds.center, bounds.extents, Quaternion.identity, swingPassThroughLayers, QueryTriggerInteraction.Ignore);
    }

    // --- HOST ---
    [Rpc(SendTo.Server)]
    void FireRpc(Vector3 origin, Vector3 direction, float distance)
    {
        if (!CanFire) return;

        direction.y = 0f;
        direction = direction.sqrMagnitude > 0.0001f ? direction.normalized : transform.forward;
        distance = Mathf.Clamp(distance, minRange, maxRange);

        // The owner moves their own player, so trust their origin unless it is far from what the host sees.
        if ((origin - Origin).sqrMagnitude > maxOriginMismatch * maxOriginMismatch)
        {
            origin = Origin;
        }

        float stopDistance = FindStopDistance(origin, direction, distance);
        ShotState shot = new ShotState
        {
            FireTime = Now,
            Origin = origin,
            Target = origin + direction * stopDistance,
            ReleaseTime = NotReleased,
        };

        _stealTarget = null;
        _stealVictim = null;
        if (TryFindPole(origin, direction, stopDistance, out Vector3 poleAnchor))
        {
            shot.OnPole = true;
            shot.Target = poleAnchor;
        }
        else if (TryFindBall(origin, direction, stopDistance, out Snowball ball, out Vector3 grabPoint))
        {
            // The grab itself happens when the scarf gets there, if the ball is still there (and still held
            // by the same player, or still lying around).
            shot.Target = grabPoint;
            _stealTarget = ball;
            _stealVictim = ball.Holder;
        }

        _shot.Value = shot;
    }

    void ServerFixedUpdate()
    {
        ShotState shot = _shot.Value;
        if (_stealTarget != null && Now >= shot.FireTime + TravelTime(shot)) TrySteal(shot);
        if (_reelBall != null) Reel(shot);
    }

    // The scarf has reached the ball: take it from its holder if they still have it, or pick it up if it is
    // still lying around, and if it hasn't moved away.
    void TrySteal(ShotState shot)
    {
        Snowball ball = _stealTarget;
        PlayerMovement victim = _stealVictim;
        _stealTarget = null;
        _stealVictim = null;

        if (ball == null || !ball.IsSpawned || ball.IsConsumed) return;
        if (victim != null ? ball.Holder != victim : !IsLyingAround(ball)) return;

        Vector3 offset = ball.transform.position - shot.Target;
        offset.y = 0f;
        if (offset.magnitude > ball.Size * 0.5f + stealMissDistance) return;

        if (victim != null) victim.ForceReleaseSnowballOnServer();

        // Dragged by hand along the scarf: kinematic, so it goes through obstacles instead of catching on them.
        _reelBall = ball;
        _reelFrom = ball.transform.position;
        _reelBody = ball.GetComponent<Rigidbody>();
        if (_reelBody != null)
        {
            _reelBodyWasKinematic = _reelBody.isKinematic;
            _reelBody.isKinematic = true;
        }
        _reeledBall.Value = ball.NetworkObject;
    }

    // Drag the stolen ball back with the scarf, to where the shooter holds a ball, then put it in their hands.
    void Reel(ShotState shot)
    {
        Snowball ball = _reelBall;
        // Gone (made into a snowman) or grabbed by someone else on the way.
        if (ball == null || !ball.IsSpawned || ball.IsConsumed || ball.IsHeld)
        {
            EndReel(giveToShooter: false);
            return;
        }

        float phase = Mathf.Clamp01((float)((Now - ReturnStart(shot)) / TravelTime(shot)));
        // Stop on the side it comes from: aiming for the front of a shooter who turned around would drag it
        // straight through them.
        Vector3 fromShooter = _reelFrom - transform.position;
        fromShooter.y = 0f;
        Vector3 side = fromShooter.sqrMagnitude > 0.01f ? fromShooter.normalized : transform.forward;
        Vector3 holdPoint = transform.position + side * (ball.Size * 0.5f + ball.HoldDistancePadding);
        holdPoint.y = _reelFrom.y;    // the ball settles on the ground once held
        Vector3 position = Vector3.Lerp(_reelFrom, holdPoint, phase);

        if (_reelBody != null) _reelBody.MovePosition(position);
        else ball.transform.position = position;

        if (phase >= 1f) EndReel(giveToShooter: true);
    }

    void EndReel(bool giveToShooter)
    {
        Snowball ball = _reelBall;
        _reelBall = null;

        if (_reelBody != null)
        {
            _reelBody.isKinematic = _reelBodyWasKinematic;
            if (!_reelBody.isKinematic)
            {
                _reelBody.linearVelocity = Vector3.zero;
                _reelBody.angularVelocity = Vector3.zero;
            }
        }
        _reelBody = null;

        // If the shooter's hands are full by now (or they fell in the water), the ball just stays where it arrived.
        if (giveToShooter && !Drowning && ball != null && ball.IsSpawned && !ball.IsHeld && !ball.IsConsumed)
        {
            _movement.TryGiveSnowballOnServer(ball);
        }

        if (IsSpawned && !_reeledBall.Value.Equals(default(NetworkObjectReference)))
        {
            _reeledBall.Value = default;
        }
    }

    [Rpc(SendTo.Server)]
    void LetGoRpc()
    {
        ShotState shot = _shot.Value;
        if (!shot.OnPole || shot.ReleaseTime != NotReleased) return;

        shot.ReleaseTime = Now;
        _shot.Value = shot;
    }

    // Distance to the first collider in the way that isn't part of the shooter, or the aimed distance.
    float FindStopDistance(Vector3 origin, Vector3 direction, float distance)
    {
        int count = Physics.RaycastNonAlloc(origin, direction, _hits, distance, stopLayers, QueryTriggerInteraction.Ignore);
        float closest = distance;
        for (int i = 0; i < count; i++)
        {
            if (_hits[i].transform.IsChildOf(transform)) continue;
            if (_hits[i].distance < closest) closest = _hits[i].distance;
        }
        return closest;
    }

    // A pole on or near the shot's path, before it stops. Poles are thin, so the check is a wide sphere.
    bool TryFindPole(Vector3 origin, Vector3 direction, float distance, out Vector3 anchor)
    {
        anchor = default;
        int count = Physics.SphereCastNonAlloc(origin, poleForgiveness, direction, _hits, distance + poleForgiveness,
            poleLayers, QueryTriggerInteraction.Ignore);

        Collider closestPole = null;
        float closest = float.MaxValue;
        for (int i = 0; i < count; i++)
        {
            Collider pole = _hits[i].collider;
            // A sphere starting inside a pole reports distance 0; measure to the pole itself instead.
            float poleDistance = _hits[i].distance > 0f ? _hits[i].distance : Vector3.Distance(origin, pole.bounds.center);
            if (poleDistance < closest)
            {
                closest = poleDistance;
                closestPole = pole;
            }
        }

        if (closestPole == null) return false;

        // The art puts an AnchorPoint near the top of the pole; otherwise use three quarters of its height.
        Transform anchorPoint = closestPole.transform.Find("AnchorPoint");
        Bounds bounds = closestPole.bounds;
        anchor = anchorPoint != null
            ? anchorPoint.position
            : new Vector3(bounds.center.x, Mathf.Lerp(bounds.min.y, bounds.max.y, 0.75f), bounds.center.z);
        return true;
    }

    // Host: nobody holds it, it isn't flying from a throw, sinking, or being dragged by another scarf.
    static bool IsLyingAround(Snowball ball) =>
        ball.CanBeGrabbed && !(ball.TryGetComponent<Rigidbody>(out var body) && body.isKinematic);

    // The nearest ball on or near the shot's path, before it stops: one another player holds, or one lying
    // around. Checked from above (ignoring height), so small balls below the scarf's height still count.
    bool TryFindBall(Vector3 origin, Vector3 direction, float distance, out Snowball found, out Vector3 grabPoint)
    {
        found = null;
        grabPoint = default;
        float closest = float.MaxValue;

        foreach (Snowball ball in FindObjectsByType<Snowball>(FindObjectsSortMode.None))
        {
            if (!ball.IsSpawned || ball.IsConsumed) continue;
            if (ball.IsHeld ? ball.Holder == _movement : !IsLyingAround(ball)) continue;

            float radius = ball.Size * 0.5f;
            Vector3 toBall = ball.transform.position - origin;
            toBall.y = 0f;
            float along = Vector3.Dot(toBall, direction);
            if (along < 0f || along - radius > distance) continue;

            float sideways = (toBall - direction * along).magnitude;
            if (sideways > radius + ballForgiveness) continue;

            if (along < closest)
            {
                closest = along;
                found = ball;
            }
        }

        if (found == null) return false;

        // The scarf grabs the side of the ball facing the shooter.
        grabPoint = found.transform.position - direction * (found.Size * 0.5f);
        return true;
    }

    // --- VISUAL (every machine) ---
    void LateUpdate()
    {
        if (!IsSpawned) return;
        if (IsOwner) UpdateCooldownDisplayVisibility();

        ShotState shot = _shot.Value;
        double now = Now;
        float travelTime = TravelTime(shot);
        double returnStart = ReturnStart(shot);

        UpdateWalkAnimation(shot, now, travelTime, returnStart);

        // Latching onto a pole: the moment the scarf reaches it (balls play theirs in OnReeledBallChanged).
        double arrival = shot.FireTime + travelTime;
        if (shot.OnPole && now >= arrival && !shot.FireTime.Equals(_latchSoundForShot))
        {
            _latchSoundForShot = shot.FireTime;
            if (now - arrival < 0.5) FreezeOrThrow.Audio.GameplaySfx.PlayScarfLatch();   // not for an old shot seen on joining
        }

        if (now < shot.FireTime || now > returnStart + travelTime)
        {
            SetScarfOut(false);
            return;
        }

        SetScarfOut(true);

        // Where the grabbing end is: flying out, holding on (pole), then reeled back to the anchor.
        Vector3 start = Origin;
        Vector3 end;
        float slack;
        if (now < shot.FireTime + travelTime)
        {
            float phase = (float)((now - shot.FireTime) / travelTime);
            end = Vector3.Lerp(shot.Origin, shot.Target, phase);
            slack = 1f - phase;                          // flutters as it leaves, taut as it arrives
        }
        else if (now < returnStart)
        {
            end = shot.Target;                           // holding the pole
            slack = 0f;
        }
        else if (_reeledBall.Value.TryGet(out NetworkObject reeled))
        {
            // Dragging a stolen ball: the end holds on to the side of the ball facing the player.
            Vector3 ballCentre = reeled.transform.position;
            Vector3 toAnchor = start - ballCentre;
            float radius = reeled.transform.lossyScale.x * 0.5f;
            end = toAnchor.sqrMagnitude > 0.0001f ? ballCentre + toAnchor.normalized * radius : ballCentre;
            slack = 0.15f;                               // taut, pulling something heavy
        }
        else
        {
            float phase = (float)((now - returnStart) / travelTime);
            end = Vector3.Lerp(shot.Target, start, phase);
            slack = 0.6f * phase;                        // ripples on the way back
        }

        Vector3 toEnd = end - start;
        float length = toEnd.magnitude;
        Vector3 direction = length > 0.001f ? toEnd / length : transform.forward;

        // The tail copy sits at the end, fringe first; the ribbon runs from the anchor to the tail's top.
        float tailLength = Mathf.Min(_tailLength, length);
        Vector3 ribbonEnd = end - direction * tailLength;
        if (_tip != null)
        {
            _tip.SetPositionAndRotation(end - direction * (tailLength * 0.5f),
                Quaternion.FromToRotation(Vector3.down, direction));
        }

        float amplitude = waveAmplitude * slack * Mathf.Clamp01(length / 3f);
        Vector3 sideways = Vector3.Cross(Vector3.up, direction);
        sideways = sideways.sqrMagnitude > 0.0001f ? sideways.normalized : transform.right;
        float time = Time.time * waveSpeed;

        for (int i = 0; i < _points.Length; i++)
        {
            float s = i / (float)(_points.Length - 1);
            float wave = Mathf.Sin(s * waveCount * 2f * Mathf.PI - time) * Mathf.Sin(s * Mathf.PI); // pinned at both ends
            _points[i] = Vector3.Lerp(start, ribbonEnd, s) + sideways * (wave * amplitude);
        }
        _ribbon.SetPositions(_points);
        CopyScarfColour();
    }

    // The walk animation hops and waddles faster the faster the player moves, which looks frantic at swing
    // speed. Pause it while hanging from a pole, and after letting go until the player is back to walking speed.
    // Worked out from the shared shot, so every machine pauses it for this player at the same time.
    void UpdateWalkAnimation(ShotState shot, double now, float travelTime, double returnStart)
    {
        Vector3 position = transform.position;
        Vector3 moved = position - _lastVisualPosition;
        moved.y = 0f;
        float speed = Time.deltaTime > 0f ? moved.magnitude / Time.deltaTime : 0f;
        _lastVisualPosition = position;

        if (!shot.OnPole)
        {
            SetWalkAnimation(true);
            return;
        }

        bool hanging = now >= shot.FireTime + travelTime && now < returnStart;
        bool afterLetGo = now >= returnStart;
        bool alreadyResumed = shot.FireTime.Equals(_walkResumedForShot);
        bool flungFast = afterLetGo && !alreadyResumed && now < returnStart + maxPauseAfterLetGo && speed > walkSpeedLimit;

        // Once the walk animation is back after letting go, keep it on (no flicker around the speed limit).
        if (afterLetGo && !flungFast) _walkResumedForShot = shot.FireTime;

        SetWalkAnimation(!(hanging || flungFast));
    }

    void SetWalkAnimation(bool playing)
    {
        if (_walkAnimator != null && _walkAnimator.enabled != playing)
        {
            _walkAnimator.enabled = playing;
        }
    }

    void SetScarfOut(bool isOut)
    {
        if (_scarfOut == isOut) return;
        _scarfOut = isOut;

        _ribbon.enabled = isOut;
        if (_tipRenderer != null) _tipRenderer.enabled = isOut;
        if (scarfTail != null) scarfTail.enabled = !isOut;
    }

    // PlayerColourTint paints the scarf with the player's colour; the ribbon and tip copy reuse that paint.
    void CopyScarfColour()
    {
        if (scarfTail == null) return;

        scarfTail.GetPropertyBlock(_colourBlock);
        _ribbon.SetPropertyBlock(_colourBlock);
        if (_tipRenderer != null) _tipRenderer.SetPropertyBlock(_colourBlock);
    }

    void CreateRibbon()
    {
        var ribbonObject = new GameObject("HookScarfRibbon");
        ribbonObject.transform.SetParent(transform, false);

        _ribbon = ribbonObject.AddComponent<LineRenderer>();
        _ribbon.useWorldSpace = true;
        _ribbon.positionCount = ribbonPoints;
        _ribbon.widthMultiplier = ribbonWidth;
        _ribbon.alignment = LineAlignment.View;           // flat ribbon always facing the camera
        _ribbon.textureMode = LineTextureMode.Tile;       // repeat the knit instead of stretching it
        _ribbon.textureScale = new Vector2(1f / Mathf.Max(0.01f, knitTileLength), 1f);
        _ribbon.generateLightingData = true;              // the scarf material is lit
        _ribbon.numCapVertices = 2;
        _ribbon.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        _ribbon.enabled = false;

        if (scarfTail != null)
        {
            _ribbon.sharedMaterial = scarfTail.sharedMaterial;
        }
        else
        {
            Shader unlit = Shader.Find("Universal Render Pipeline/Unlit");
            if (unlit != null) _ribbon.material = new Material(unlit);
        }
    }

    // A copy of the scarf tail that rides at the tip, so the real one is never moved
    // (PlayerVisualAnimator sways it every frame).
    void CreateTip()
    {
        if (scarfTail == null || !scarfTail.TryGetComponent<MeshFilter>(out var tailMesh)) return;

        var tipObject = new GameObject("HookScarfTip");
        tipObject.transform.SetParent(transform, false);
        tipObject.transform.localScale = scarfTail.transform.lossyScale;
        tipObject.AddComponent<MeshFilter>().sharedMesh = tailMesh.sharedMesh;

        _tipRenderer = tipObject.AddComponent<MeshRenderer>();
        _tipRenderer.sharedMaterials = scarfTail.sharedMaterials;
        _tipRenderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        _tipRenderer.enabled = false;

        _tip = tipObject.transform;
        _tailLength = tailMesh.sharedMesh.bounds.size.y * scarfTail.transform.lossyScale.y;
    }

    void UpdateCooldownDisplayVisibility()
    {
        if (_cooldownDisplay == null) return;
        bool shouldShow = !IsMatchLocked;
        if (_cooldownDisplay.gameObject.activeSelf != shouldShow)
        {
            _cooldownDisplay.gameObject.SetActive(shouldShow);
        }
    }
}
