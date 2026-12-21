using Unity.Netcode;
using UnityEngine;
using Quaternion = UnityEngine.Quaternion;
using Vector2 = UnityEngine.Vector2;
using Vector3 = UnityEngine.Vector3;
using FreezeOrThrow.Audio;
using FreezeOrThrow.Core;
using FreezeOrThrow.Visuals;
using FreezeOrThrow.UI;


[RequireComponent(typeof(Rigidbody), typeof(Collider), typeof(PlayerInputHandler))]
[RequireComponent(typeof(PlayerAimController))]
public class PlayerMovement : NetworkBehaviour
{
    private PlayerInputHandler _inputHandler;
    private PlayerAimController _aimController;
    private Rigidbody _rb;
    private Collider _playerCollider;
    private MatchState _matchState;

    [Header("Movement Speeds")]
    public float moveSpeed = 6f;
    public float aimingMoveSpeed = 4.2f;
    public float rollingMoveSpeed = 3.8f;
    public float rotationSpeed = 15f;

    [Header("Tank Controls")]
    public bool useTankControlsWhileRolling = false;
    public float tankTurnSpeed = 140f;  // degrees per sec

    [Header("Snowball Grab")]
    public float grabRange = 2.2f;

    [Header("Snowball Create & Throw")]
    public NetworkObject snowballPrefab;
    public float throwHorizontalSpeed = 14f; // controls arc speed (higher = flatter/faster, lower = higher lob)
    public float aimMaxRange = 12f;
    public float createCooldown = 1.0f;

    [Header("Push")]
    public float pushRange = 1.8f;
    public float pushRadius = 1.2f;
    public float pushCooldown = 0.8f;
    public float playerPushSpeed = 12f;     // knockback burst when shoving another player
    public float knockbackDrag = 16f;       // how quickly knockback slides to a stop
    public float snowballLaunchSpeed = 16f;

    [Header("Stun")]
    [SerializeField] private GameObject stunVisual; // Optional: translucent blue ice cube child on the Player prefab
    [SerializeField] private float stunInvulnerabilityDuration = 2.0f;
    [SerializeField] private float invulnerabilityBlinkInterval = 0.1f;

    private float _stunTimer;
    private float _stunInvulnerableTimer;
    private float _blinkTimer;
    private bool _visualHidden;
    private MeshRenderer[] _visualRenderers;
    private float _nextCreateTime;
    private float _nextPushTime;
    private Vector3 _knockbackVelocity;
    
    //private bool _waitingForRollTransition;

    [Header("Obstacle Blocking")]
    public LayerMask obstacleLayers;

    // Network-synced rolling state so the Server / Snowball.cs knows when this player is in RollingSnowball mode
    // private readonly NetworkVariable<bool> _netIsRollingSnowball = new NetworkVariable<bool>(
    //     false,
    //     NetworkVariableReadPermission.Everyone,
    //     NetworkVariableWritePermission.Owner
    // );

    // Server-authoritative reference to the snowball this player is currently rolling
    private readonly NetworkVariable<NetworkObjectReference> _heldSnowballRef = new NetworkVariable<NetworkObjectReference>(
        default,
        NetworkVariableReadPermission.Everyone,
        NetworkVariableWritePermission.Server
    );

    // server-authoritative player state
    private readonly NetworkVariable<PlayerState> _netState = new NetworkVariable<PlayerState>(
        PlayerState.EmptyHanded,
        NetworkVariableReadPermission.Everyone,
        NetworkVariableWritePermission.Server
    );

    private readonly NetworkVariable<bool> _netIsStunned = new NetworkVariable<bool>(
        false,
        NetworkVariableReadPermission.Everyone,
        NetworkVariableWritePermission.Server
    );

    private readonly NetworkVariable<bool> _netIsStunInvulnerable = new NetworkVariable<bool>(
        false,
        NetworkVariableReadPermission.Everyone,
        NetworkVariableWritePermission.Server
    );

    private bool IsMatchLocked => (_matchState != null && !_matchState.IsPlaying) || InGamePauseMenu.IsOpen;
    //public bool IsRollingSnowball => _heldSnowballRef.Value.TryGet(out _);
    public bool IsRollingSnowball => _netState.Value == PlayerState.RollingSnowball;
    public bool IsHoldingFreshSnowball => _netState.Value == PlayerState.HoldingFreshSnowball;
    public bool IsStunned => _netIsStunned.Value;
    public bool IsStunInvulnerable => _netIsStunned.Value || _netIsStunInvulnerable.Value;
    public Snowball HeldSnowball =>
        _heldSnowballRef.Value.TryGet(out NetworkObject ballObj) && ballObj.TryGetComponent<Snowball>(out var ball) ? ball : null;
    private bool IsDrowning => TryGetComponent<PlayerDrowning>(out var drowning) && drowning.IsDrowning;


    private void Awake()
    {
        _inputHandler = GetComponent<PlayerInputHandler>();
        _aimController = GetComponent<PlayerAimController>();
        _rb = GetComponent<Rigidbody>();
        _playerCollider = GetComponent<Collider>();

        var visualAnim = GetComponentInChildren<PlayerVisualAnimator>(true);
        _visualRenderers = visualAnim != null
            ? visualAnim.GetComponentsInChildren<MeshRenderer>(true)
            : GetComponentsInChildren<MeshRenderer>(true);
    }

    public override void OnNetworkSpawn()
    {
        _matchState = FindFirstObjectByType<MatchState>();
        
        if (IsServer)
        {
            transform.position = new Vector3(OwnerClientId * 3f, 2.5f, 0f);
        }

        if (IsOwner)
        {
            _inputHandler.OnGrabDropPressed += HandleGrabDropPressed;
            _inputHandler.OnCreatePressed += HandleCreatePressed;
            _inputHandler.OnPushThrowPressed += HandlePushThrowPressed;
            _inputHandler.OnThrowPressed += HandleThrowPressed;
            _inputHandler.OnCancelPressed += HandleCancelPressed;
            _inputHandler.SetState(_netState.Value);
            
            if (_netIsStunned.Value) GameplaySfx.SetDizzy(NetworkObjectId, true);
        }
        else
        {
            _inputHandler.enabled = false;
            _aimController.enabled = false;
            _rb.isKinematic = true;
        }

        _heldSnowballRef.OnValueChanged += OnHeldSnowballChanged;
        _netState.OnValueChanged += OnStateChanged;
        _netIsStunned.OnValueChanged += OnStunChanged;
        _netIsStunInvulnerable.OnValueChanged += OnStunInvChanged;

        if (stunVisual != null) stunVisual.SetActive(_netIsStunned.Value);

        // apply collision ignore if this player was already holding a ball when we spawned
        ApplyCollisionIgnore(_heldSnowballRef.Value, true);
    }

    public override void OnNetworkDespawn()
    {
        _heldSnowballRef.OnValueChanged -= OnHeldSnowballChanged;
        _netState.OnValueChanged -= OnStateChanged;
        _netIsStunned.OnValueChanged -= OnStunChanged;
        _netIsStunInvulnerable.OnValueChanged -= OnStunInvChanged;
        SetVisualHidden(false);

        if (IsOwner)
        {
            _inputHandler.OnGrabDropPressed -= HandleGrabDropPressed;
            _inputHandler.OnCreatePressed -= HandleCreatePressed;
            _inputHandler.OnPushThrowPressed -= HandlePushThrowPressed;
            _inputHandler.OnThrowPressed -= HandleThrowPressed;
            _inputHandler.OnCancelPressed -= HandleCancelPressed;

            _aimController.StopAiming();
            GameplaySfx.SetDizzy(NetworkObjectId, false);
        }

        if (IsServer)
        {
            ForceReleaseSnowballOnServer();
        }
    }
    
    private void Update()
    {
        // stun check and timer
        if (IsServer)
        {
            if(_netIsStunned.Value)
            {
                _stunTimer -= Time.deltaTime;
                if (_stunTimer <= 0f)
                {
                    _stunTimer = 0f;
                    _netIsStunned.Value = false;

                    if (stunInvulnerabilityDuration > 0f)
                    {
                        _stunInvulnerableTimer = stunInvulnerabilityDuration;
                        _netIsStunInvulnerable.Value = true;
                    }
                }
            } else if (_netIsStunInvulnerable.Value)
            {
                _stunInvulnerableTimer -= Time.deltaTime;
                if (_stunInvulnerableTimer <= 0f)
                {
                    _stunInvulnerableTimer = 0f;
                    _netIsStunInvulnerable.Value = false;
                }
            }
        }

        // stun visual
        if (_netIsStunInvulnerable.Value)
        {
            _blinkTimer += Time.deltaTime;
            float interval = Mathf.Max(0.02f, invulnerabilityBlinkInterval);
            bool hide = Mathf.FloorToInt(_blinkTimer / interval) % 2 == 1;
            SetVisualHidden(hide);
        } else if (_visualHidden)
        {
            SetVisualHidden(false);
        }
    }

    private void FixedUpdate()
    {
        if (IsMatchLocked || !IsOwner) return;
        if (IsDrowning)
        {
            _knockbackVelocity = Vector3.zero;
            return;
        }

        // knockback calculations
        Vector3 knockbackDelta = Vector3.zero;
        if (_knockbackVelocity.sqrMagnitude > 0.001f)
        {
            knockbackDelta = _knockbackVelocity * Time.fixedDeltaTime;
            _knockbackVelocity = Vector3.MoveTowards(_knockbackVelocity, Vector3.zero, knockbackDrag * Time.fixedDeltaTime);
        }

        if (IsStunned)
        {
            if (knockbackDelta.sqrMagnitude > 0f)
            {
                _rb.MovePosition(_rb.position + knockbackDelta);
            }
            return;
        }

        // Yield movement control while swinging on a grapple pole
        if (TryGetComponent<GrappleHook>(out var grapple) && grapple.IsSwinging) return;
        if (TryGetComponent<HookShot>(out var hookShot) && hookShot.IsSwinging) return;

        // movement and aim logic
        Vector3 moveDelta;
        Quaternion nextRot = _rb.rotation;
        if (IsHoldingFreshSnowball)
        {
            // walk freely with WASD while facing the aim reticle
            Vector2 moveInput = _inputHandler.standardMoveInput;
            Vector3 moveDir = new Vector3(moveInput.x, 0f, moveInput.y).normalized;
            moveDelta = moveDir * aimingMoveSpeed * Time.fixedDeltaTime;

            if (_aimController != null && _aimController.AimDirection.sqrMagnitude > 0.001f)
            {
                Quaternion aimRot = Quaternion.LookRotation(_aimController.AimDirection);
                nextRot = Quaternion.Slerp(_rb.rotation, aimRot, rotationSpeed * Time.fixedDeltaTime);
            }
        } else if (IsRollingSnowball && useTankControlsWhileRolling)
        {
            // tank controls (optional)
            Vector2 tankInput = _inputHandler.tankMoveInput;
            float turn = tankInput.x * tankTurnSpeed * Time.fixedDeltaTime;
            nextRot = _rb.rotation * Quaternion.Euler(0f, turn, 0f);
            moveDelta = (nextRot * Vector3.forward) * (tankInput.y * rollingMoveSpeed * Time.fixedDeltaTime);
        } else
        {
            // regular movement
            Vector2 moveInput = IsRollingSnowball ? _inputHandler.tankMoveInput : _inputHandler.standardMoveInput;
            Vector3 moveDir = new Vector3(moveInput.x, 0f, moveInput.y).normalized;
            float activeSpeed = IsRollingSnowball ? rollingMoveSpeed : moveSpeed;

            moveDelta = moveDir * activeSpeed * Time.fixedDeltaTime;
            if (moveDir != Vector3.zero) {
                Quaternion targetRot = Quaternion.LookRotation(moveDir);
                nextRot = Quaternion.Slerp(_rb.rotation, targetRot, rotationSpeed * Time.fixedDeltaTime);
            }
        }

        moveDelta += knockbackDelta;

        // if rolling snowball, prevent pushing or swinging into obstacles
        if (IsRollingSnowball && 
            _heldSnowballRef.Value.TryGet(out NetworkObject ballObj) &&
            ballObj.TryGetComponent<Snowball>(out var heldBall))
        {
            FilterMovementForSnowball(heldBall, ref moveDelta, ref nextRot);
        }

        _rb.MovePosition(_rb.position + moveDelta);
        _rb.MoveRotation(nextRot);
    }

    private void LateUpdate()
    {
        if (!IsOwner || IsServer) return;

        if (_heldSnowballRef.Value.TryGet(out NetworkObject ballObj) &&
            ballObj.TryGetComponent<Snowball>(out var heldBall))
        {
            heldBall.UpdateLocalHolderVisual(transform, IsHoldingFreshSnowball);
        }
    }
    
    // --- HANDLER FUNCTIONS ---
    private void HandleGrabDropPressed()
    {
        if (IsMatchLocked || !IsOwner || IsStunned || IsDrowning) return;
        RequestGrabOrDropRpc();
    }

    private void HandleCreatePressed()
    {
        if (IsMatchLocked || !IsOwner || IsStunned || IsDrowning) return;

        if (_netState.Value == PlayerState.EmptyHanded)
        {
            RequestCreateSnowballRpc();
        }
        else if (_netState.Value == PlayerState.HoldingFreshSnowball)
        {
            RequestStartRollingRpc();
        }
    }

    private void HandleThrowPressed()
    {
        if (!IsOwner || IsStunned || IsDrowning || IsMatchLocked) return;

        if (_netState.Value == PlayerState.HoldingFreshSnowball)
        {
            Vector3 targetPoint = _aimController != null
                ? _aimController.AimPoint
                : transform.position + transform.forward * 6f;
            RequestThrowSnowballRpc(targetPoint);
        }
    }

    private void HandleCancelPressed()
    {
        if (!IsOwner || IsStunned || IsDrowning || IsMatchLocked) return;

        if (_netState.Value == PlayerState.HoldingFreshSnowball)
        {
            RequestGrabOrDropRpc();
        }
    }

    private void HandlePushThrowPressed()
    {
        if (IsMatchLocked || !IsOwner || IsStunned || IsDrowning) return;

        if (_netState.Value == PlayerState.RollingSnowball || _netState.Value == PlayerState.EmptyHanded)
        {
            RequestPushRpc(transform.forward);
        }
    }

    // --- REQUEST RPC FUNCTIONS ---
    [Rpc(SendTo.Server)]
    private void RequestGrabOrDropRpc()
    {
        if (IsStunned) return;

        // if already holding snowball, cancel (if fresh) or drop (if rolling)
        if (_heldSnowballRef.Value.TryGet(out NetworkObject heldObj))
        {
            if (_netState.Value == PlayerState.HoldingFreshSnowball)
            {
                heldObj.Despawn();
            } else if (heldObj.TryGetComponent<Snowball>(out var heldBall))
            {
                heldBall.ReleaseHolder(this);
            }

            _heldSnowballRef.Value = default;
            _netState.Value = PlayerState.EmptyHanded;
            return;
        }

        // else, find closest snowball in range
        Collider[] hits = Physics.OverlapSphere(transform.position, grabRange);
        Snowball closestBall = null;
        float closestDist = float.MaxValue;

        foreach (var hit in hits)
        {
            if (hit.TryGetComponent<Snowball>(out var ball) && ball.CanBeGrabbed)
            {
                // measure from surface of snowball to account for snowball size
                float dist = Vector3.Distance(transform.position, ball.transform.position) - ball.Size * 0.5f;
                if (dist <= grabRange && dist < closestDist)
                {
                    closestDist = dist;
                    closestBall = ball;
                }
            }
        }

        if (closestBall != null && closestBall.TryAssignHolder(this, startAsFresh: false))
        {
            _heldSnowballRef.Value = closestBall.NetworkObject;
            _netState.Value = PlayerState.RollingSnowball;
        }
    }

    [Rpc(SendTo.Server)]
    private void RequestCreateSnowballRpc()
    {
        if (IsStunned || _netState.Value != PlayerState.EmptyHanded || snowballPrefab == null) return;
        if (Time.time < _nextCreateTime) return;

        _nextCreateTime = Time.time + createCooldown;

        Vector3 spawnPos = transform.position + transform.forward * 0.9f + Vector3.up * 0.8f;
        NetworkObject ballObj = Instantiate(snowballPrefab, spawnPos, Quaternion.identity);
        ballObj.Spawn();

        if (ballObj.TryGetComponent<Snowball>(out var ball) && ball.TryAssignHolder(this, startAsFresh: true))
        {
            _heldSnowballRef.Value = ballObj;
            _netState.Value = PlayerState.HoldingFreshSnowball;
        }
    }

    [Rpc(SendTo.Server)]
    private void RequestStartRollingRpc()
    {
        if (IsStunned || _netState.Value != PlayerState.HoldingFreshSnowball) return;

        if (_heldSnowballRef.Value.TryGet(out NetworkObject ballObj) &&
            ballObj.TryGetComponent<Snowball>(out var ball))
        {
            ball.StartRolling(this);
            _netState.Value = PlayerState.RollingSnowball;
        }
    }

    [Rpc(SendTo.Server)]
    private void RequestThrowSnowballRpc(Vector3 targetPoint)
    {
        if (IsStunned || _netState.Value != PlayerState.HoldingFreshSnowball) return;

        if (_heldSnowballRef.Value.TryGet(out NetworkObject ballObj) &&
            ballObj.TryGetComponent<Snowball>(out var ball))
        {
            ball.ThrowToPoint(this, targetPoint, throwHorizontalSpeed);
        }

        _heldSnowballRef.Value = default;
        _netState.Value = PlayerState.EmptyHanded;
    }

    [Rpc(SendTo.Server)]
    private void RequestPushRpc(Vector3 pushDir)
    {
        if (IsStunned || Time.time < _nextPushTime) return;

        pushDir.y = 0f;
        pushDir = pushDir.sqrMagnitude > 0.001f ? pushDir.normalized : transform.forward;
        _nextPushTime = Time.time + pushCooldown;

        // 1. holding a rolling snowball -> launch it forward
        if (_netState.Value == PlayerState.RollingSnowball)
        {
            if (_heldSnowballRef.Value.TryGet(out NetworkObject ballObj) &&
                ballObj.TryGetComponent<Snowball>(out var heldBall))
            {
                heldBall.Launch(this, pushDir, snowballLaunchSpeed);
            }

            _heldSnowballRef.Value = default;
            _netState.Value = PlayerState.EmptyHanded;
            return;
        }

        // 2. empty handed -> shove players and loose snowballs in front
        if (_netState.Value != PlayerState.EmptyHanded) return;

        Vector3 pushCenter = transform.position + pushDir * (pushRange * 0.6f);
        Collider[] hits = Physics.OverlapSphere(pushCenter, pushRadius);

        foreach (var hit in hits)
        {
            if (hit.TryGetComponent<PlayerMovement>(out var otherPlayer) && otherPlayer != this)
            {
                Vector3 away = otherPlayer.transform.position - transform.position;
                away.y = 0f;
                Vector3 dir = away.sqrMagnitude > 0.001f ? away.normalized : pushDir;
                otherPlayer.ApplyKnockbackOnServer(dir * playerPushSpeed);
                continue;
            }

            if (hit.TryGetComponent<Snowball>(out var ball) && ball.CanBeGrabbed)
            {
                Vector3 away = ball.transform.position - transform.position;
                away.y = 0f;
                Vector3 dir = away.sqrMagnitude > 0.001f ? away.normalized : pushDir;
                ball.Launch(this, dir, snowballLaunchSpeed);
            }
        }
    }

    // --- CALLBACK FUNCTIONS ---
    private void OnHeldSnowballChanged(NetworkObjectReference prev, NetworkObjectReference curr)
    {
        // re enable collision with old snowball, ignore collision with newly held snowball
        ApplyCollisionIgnore(prev, false);
        ApplyCollisionIgnore(curr, true);
    }

    private void OnStateChanged(PlayerState previous, PlayerState current)
    {
        //_waitingForRollTransition = false;
        if (!IsOwner) return;

        _inputHandler.SetState(current);
        if (current == PlayerState.HoldingFreshSnowball)
        {
            _aimController.BeginAiming(aimMaxRange, FindNearestOtherPlayer());
        } else
        {
            _aimController.StopAiming();
        }
    }

    private void OnStunChanged(bool previous, bool current)
    {
        if (stunVisual != null)
        {
            stunVisual.SetActive(current);
        }
        

        if (IsOwner)
        {
            GameplaySfx.SetDizzy(NetworkObjectId, current);
            if (current && _aimController != null) _aimController.StopAiming();
        }
    }

    private void OnStunInvChanged(bool previous, bool current)
    {
        _blinkTimer = 0f;
        if (!current) SetVisualHidden(false);
    }

    // --- PUBLIC FUNCTIONS ---
    // to be called usually by server systems (freeze penalty, ring-out, steal power-up, etc)
    public void ForceReleaseSnowballOnServer()
    {
        if (!IsServer) return;

        if (_heldSnowballRef.Value.TryGet(out NetworkObject heldObj) &&
            heldObj.TryGetComponent<Snowball>(out var heldBall))
        {
            heldBall.ReleaseHolder(this);
        }
        _heldSnowballRef.Value = default;
        _netState.Value = PlayerState.EmptyHanded;
    }

    public void ApplyKnockbackOnServer(Vector3 velocity)
    {
        if (!IsServer) return;
        ApplyKnockbackOwnerRpc(velocity);
    }

    [Rpc(SendTo.Owner)]
    private void ApplyKnockbackOwnerRpc(Vector3 velocity)
    {
        velocity.y = 0f;
        _knockbackVelocity = velocity;
    }
    
    /// <summary>
    /// Universal server-side stun usable by thrown snowballs, freeze penalty, bombs, etc.
    /// </summary>
    /// <param name="duration"></param>
    public void ApplyStunOnServer(float duration)
    {
        if (!IsServer || duration <= 0f) return;
        if (_netIsStunned.Value || _netIsStunInvulnerable.Value) return;

        ForceReleaseSnowballOnServer();
        _stunTimer = Mathf.Max(_stunTimer, duration);
        _netIsStunned.Value = true;
    }

    // Puts a free snowball in this player's hands, rolling it whatever its size (e.g. one stolen with the
    // scarf). Only with empty hands; returns false if the player can't take it.
    public bool TryGiveSnowballOnServer(Snowball ball)
    {
        if (!IsServer || ball == null || _netState.Value != PlayerState.EmptyHanded) return false;
        if (!ball.TryAssignHolder(this, startAsFresh: false)) return false;

        _heldSnowballRef.Value = ball.NetworkObject;
        _netState.Value = PlayerState.RollingSnowball;
        return true;
    }

    // --- HELPER FUNCTIONS ---
    private void ApplyCollisionIgnore(NetworkObjectReference ballRef, bool ignore)
    {
        if (_playerCollider == null) return;

        if (ballRef.TryGet(out NetworkObject ballObj) && ballObj.TryGetComponent<Collider>(out var ballCol))
        {
            Physics.IgnoreCollision(_playerCollider, ballCol, ignore);
        }
    }

    private void FilterMovementForSnowball(Snowball heldBall, ref Vector3 moveDelta, ref Quaternion nextRot)
    {
        if (obstacleLayers.value == 0) return;

        float radius = heldBall.Size * 0.5f;
        float castRadius = radius * 0.95f;
        float distanceInFront = radius + heldBall.HoldDistancePadding;

        // use snowball's idea position relative to the player so client latency doesn't affect blocking
        Vector3 idealBallPos = _rb.position + (transform.forward * distanceInFront);
        idealBallPos.y = heldBall.transform.position.y;

        const float backstep = 0.1f;
        const float skin = 0.02f;

        // 1. Block or slide linear movement if snowball hits obstacle
        if (moveDelta.sqrMagnitude > 0.000001f)
        {
            Vector3 moveDir = moveDelta.normalized;
            float moveDist = moveDelta.magnitude;

            if (Physics.SphereCast(idealBallPos - moveDir * backstep, castRadius, moveDir,
                out RaycastHit hit, moveDist + backstep + skin, obstacleLayers, QueryTriggerInteraction.Ignore))
            {
                Vector3 flatNormal = new Vector3(hit.normal.x, 0f, hit.normal.z).normalized;
                if (flatNormal.sqrMagnitude > 0.001f)
                {
                    Vector3 slideDelta = Vector3.ProjectOnPlane(moveDelta, flatNormal);
                    slideDelta.y = 0f;

                    // second check so player can't slide into a corner
                    if (slideDelta.sqrMagnitude > 0.00001f)
                    {
                        Vector3 slideDir = slideDelta.normalized;
                        if (Physics.SphereCast(idealBallPos - slideDir * backstep, castRadius, slideDir,
                            out _, slideDelta.magnitude + backstep + skin, obstacleLayers, QueryTriggerInteraction.Ignore))
                        {
                            slideDelta = Vector3.zero;
                        }
                    }

                    moveDelta = slideDelta;
                }
                else
                {
                    moveDelta = Vector3.zero;
                }
            }
        }

        // 2. Prevent rolling snowball into an obstacle
        Vector3 movedBallStart = idealBallPos + moveDelta;
        Vector3 proposedBallPos = (_rb.position + moveDelta) + ((nextRot * Vector3.forward) * distanceInFront);
        proposedBallPos.y = idealBallPos.y;

        Vector3 rotDelta = proposedBallPos - movedBallStart;
        rotDelta.y = 0f;

        if (rotDelta.sqrMagnitude > 0.00001f)
        {
            Vector3 rotDir = rotDelta.normalized;
            if (Physics.SphereCast(movedBallStart - rotDir * backstep, castRadius, rotDir,
                out _, rotDelta.magnitude + backstep + skin, obstacleLayers, QueryTriggerInteraction.Ignore))
            {
                nextRot = _rb.rotation;
            }
        }
    }

    private Transform FindNearestOtherPlayer()
    {
        PlayerMovement[] players = FindObjectsByType<PlayerMovement>(FindObjectsSortMode.None);
        Transform closest = null;
        float closestDist = aimMaxRange;

        foreach (var p in players)
        {
            if (p == this) continue;

            float dist = Vector3.Distance(transform.position, p.transform.position);
            if (dist <= closestDist)
            {
                closestDist = dist;
                closest = p.transform;
            }
        }

        return closest;
    }

    private void SetVisualHidden(bool hidden)
    {
        if (_visualHidden == hidden || _visualRenderers == null) return;
        _visualHidden = hidden;

        foreach (var r in _visualRenderers)
        {
            if (r != null) r.forceRenderingOff = hidden;
        }
    }
}