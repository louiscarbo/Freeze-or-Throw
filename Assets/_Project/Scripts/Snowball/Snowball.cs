using Unity.Netcode;
using UnityEngine;
using FreezeOrThrow.Audio;

[RequireComponent(typeof(SphereCollider), typeof(Rigidbody))]
public class Snowball : NetworkBehaviour
{
    private enum HoldMode { None, Fresh, Rolling}

    [Header("Size Settings")]
    [SerializeField] private float minSize = 1f;
    [SerializeField] private float maxSize = 5f;
    [SerializeField] private float snowCollectRate = 25f;
    [SerializeField] private float snowToSizeRatio = 0.02f;

    [Header("Fresh / Throw Settings")]
    [SerializeField] private float freshHoldHeight = 0.8f;
    [SerializeField] private float freshHoldDistance = 0.9f;
    [SerializeField] private float throwArcHeight = 2.8f;         // Peak height above the throw/target
    [SerializeField] private float throwGravityMultiplier = 4.0f; // Higher = snappier, less floaty lob
    [SerializeField] private float throwStunDuration = 2.0f;
    [SerializeField] private float maxThrownLifetime = 3.0f;

    private bool _isThrown = false;
    private PlayerMovement _thrower;
    private float _thrownTimer = 0f;

    [Header("Push / Launch Settings")]
    [SerializeField] private float launchMinStunDuration = 1.0f;     // Stun when launched at minSize
    [SerializeField] private float launchMaxStunDuration = 3.0f;    // Stun when launched at maxSize
    [Range(0f, 1f)]
    [SerializeField] private float launchMinStunProgress = 0.35f;    // Below this, no stun
    [SerializeField] private bool destroySmallOnLaunchHit = true;   // True = shatter instantly, False = keep size
    [SerializeField] private float launchHitSizeLoss = 1.0f;        // Size lost on hitting a player
    [SerializeField] private float launchDeceleration = 10f;        // Horizontal slowdown across snow
    [SerializeField] private float launchStopSpeed = 2.0f;          // Speed below which it stops being hazardous
    [SerializeField] private float maxLaunchedLifetime = 4.0f;

    private bool _isLaunched = false;
    private PlayerMovement _launcher;
    private float _launchedTimer = 0f;

    [Header("Melting / Cleanup")]
    [Range(0f, 1f)]
    [SerializeField] private float meltBelowProgress = 0.2f;   // 0 = minSize, 1 = maxSize
    [SerializeField] private float unattendedMeltDelay = 5.0f; // Seconds unheld before melting starts
    [SerializeField] private float meltRate = 0.45f;           // Size units lost per second
    [SerializeField] private float despawnSize = 0.25f;        // Despawns once melted down to this size

    private float _unattendedTimer = 0f;

    [Header("Follow Settings")]
    [SerializeField] private float holdDistancePadding = 0.75f; // Extra spacing between player and snowball surface
    [SerializeField] private float followSmoothSpeed = 25f;
    [SerializeField] private LayerMask groundLayers;
    private HoldMode _holdMode = HoldMode.None;

    [Header("Snowman Building")]
    [SerializeField] private NetworkObject snowmanPrefab;

    [Header("Debug Visualization")]
    [SerializeField] private bool showSnowCheckGizmo = true;

    private NetworkVariable<float> networkSize = new NetworkVariable<float>(
        1f,
        NetworkVariableReadPermission.Everyone,
        NetworkVariableWritePermission.Server
    );

    private Rigidbody _rb;
    private PlayerMovement _holder;
    private Vector3 _lastPosition;
    private bool hasPrintedFull = false;
    private bool isCollectingSnow = false;
    private bool _consumed = false;
    // parameters for visual position
    private int _lastLocalVisualFrame = -1;
    private Vector3 _lastLocalVisualPos;
    private Quaternion _localVisualRot;

    public float Size => networkSize.Value;
    public bool IsFull => networkSize.Value >= maxSize;
    public bool IsHeld => _holder != null;
    public PlayerMovement Holder => _holder; // server only
    public bool IsConsumed => _consumed;
    public float HoldDistancePadding => holdDistancePadding;
    public bool CanBeGrabbed => _holder == null && !_consumed && !_isThrown && !_isLaunched;

    // Host only: raised when a player throws a fresh snowball (the tutorial listens to it).
    public static event System.Action<PlayerMovement> OnThrown;

    private void Awake()
    {
        _rb = GetComponent<Rigidbody>();
    }

    public override void OnNetworkSpawn()
    {
        if (IsServer)
        {
            networkSize.Value = minSize;
            _lastPosition = transform.position;
        }
        else if (_rb != null)
        {
            _rb.isKinematic = true;
        }

        UpdateVisualScale(networkSize.Value);
        networkSize.OnValueChanged += OnSizeChanged;
    }

    public override void OnNetworkDespawn()
    {
        networkSize.OnValueChanged -= OnSizeChanged;
    }

    public bool TryAssignHolder(PlayerMovement player, bool startAsFresh = false)
    {
        if (!IsServer || _holder != null || _consumed || _isThrown || player == null) return false;

        _holder = player;
        _holdMode = startAsFresh ? HoldMode.Fresh : HoldMode.Rolling;
        _lastPosition = transform.position;
        _unattendedTimer = 0f;

        return true;
    }

    public void StartRolling(PlayerMovement player)
    {
        if (!IsServer || _holder != player) return;

        _holdMode = HoldMode.Rolling;
        _lastPosition = transform.position;
    }

    public void ReleaseHolder(PlayerMovement player)
    {
        if (!IsServer || _holder != player) return;

        _holder = null;
        _holdMode = HoldMode.None;
        isCollectingSnow = false;
        if (_rb != null)
        {
            _rb.linearVelocity = new Vector3(0f, _rb.linearVelocity.y, 0f);
            _rb.angularVelocity = Vector3.zero;
        }
        _lastPosition = transform.position;
    }

    public void ThrowToPoint(PlayerMovement player, Vector3 targetPoint, float horizontalSpeed)
    {
        if (!IsServer || _holder != player) return;

        Vector3 flatToTarget = targetPoint - player.transform.position;
        flatToTarget.y = 0f;
        Vector3 dir = flatToTarget.sqrMagnitude > 0.001f ? flatToTarget.normalized : player.transform.forward;

        float radius = networkSize.Value * 0.5f;
        Vector3 launchPos = player.transform.position + dir * (radius + holdDistancePadding);
        launchPos.y = player.transform.position.y + freshHoldHeight;

        Vector3 flatDisp = new Vector3(targetPoint.x - launchPos.x, 0f, targetPoint.z - launchPos.z);

        // Scale arc slightly with distance so short throws aren't overly steep
        float arcHeight = Mathf.Lerp(throwArcHeight * 0.45f, throwArcHeight, Mathf.Clamp01(flatDisp.magnitude / 10f));
        float peakY = Mathf.Max(launchPos.y, targetPoint.y) + arcHeight;

        float gravity = Mathf.Abs(Physics.gravity.y) * Mathf.Max(1f, throwGravityMultiplier);
        float riseHeight = Mathf.Max(0.05f, peakY - launchPos.y);
        float fallHeight = Mathf.Max(0.05f, peakY - targetPoint.y);

        float vY = Mathf.Sqrt(2f * gravity * riseHeight);
        float timeUp = vY / gravity;
        float timeDown = Mathf.Sqrt(2f * fallHeight / gravity);
        float totalTime = Mathf.Max(0.1f, timeUp + timeDown);

        Vector3 vXZ = flatDisp / totalTime;

        _holder = null;
        _holdMode = HoldMode.None;
        _isThrown = true;
        _thrower = player;
        _thrownTimer = 0f;
        isCollectingSnow = false;

        if (_rb != null)
        {
            _rb.useGravity = true;
            _rb.linearDamping = 0f;
            _rb.position = launchPos;
            _rb.linearVelocity = vXZ + Vector3.up * vY;
            _rb.angularVelocity = Vector3.zero;
        }
        _lastPosition = launchPos;

        PlayThrowSfxRpc();
        OnThrown?.Invoke(player);
    }

    public void Launch(PlayerMovement player, Vector3 flatDirection, float launchSpeed)
    {
        if (!IsServer || _consumed || _isThrown) return;
        if (_holder != null && _holder != player) return;

        Vector3 dir = new Vector3(flatDirection.x, 0f, flatDirection.z);
        dir = dir.sqrMagnitude > 0.001f ? dir.normalized : player.transform.forward;

        _holder = null;
        _holdMode = HoldMode.None;
        _isLaunched = true;
        _launcher = player;
        _launchedTimer = 0f;
        _unattendedTimer = 0f;
        isCollectingSnow = false;

        if (_rb != null)
        {
            _rb.useGravity = true;
            _rb.linearVelocity = dir * launchSpeed;
            _rb.angularVelocity = Vector3.zero;
        }

        _lastPosition = transform.position;
        PlayThrowSfxRpc();
    }

    private void FixedUpdate()
    {
        if (!IsServer || _rb == null) return;
        
        if (_isThrown)
        {
            if (throwGravityMultiplier > 1f)
            {
                _rb.AddForce(Physics.gravity * (throwGravityMultiplier - 1f), ForceMode.Acceleration);
            }

            _thrownTimer += Time.fixedDeltaTime;
            if (_thrownTimer >= maxThrownLifetime && !_consumed)
            {
                _consumed = true;
                NetworkObject.Despawn(true);
            }
            return;
        }

        if (_isLaunched)
        {
            _launchedTimer += Time.fixedDeltaTime;

            Vector3 flatVel = new Vector3(_rb.linearVelocity.x, 0f, _rb.linearVelocity.z);
            float speed = flatVel.magnitude;

            if (speed > 0.05f)
            {
                float ballRad = Mathf.Max(0.1f, networkSize.Value * 0.5f);
                Vector3 rollAxis = Vector3.Cross(Vector3.up, flatVel.normalized);
                float angleDegrees = (speed * Time.fixedDeltaTime / ballRad) * Mathf.Rad2Deg;
                _rb.MoveRotation(Quaternion.AngleAxis(angleDegrees, rollAxis) * _rb.rotation);
            }

            flatVel = Vector3.MoveTowards(flatVel, Vector3.zero, launchDeceleration * Time.fixedDeltaTime);
            _rb.linearVelocity = new Vector3(flatVel.x, _rb.linearVelocity.y, flatVel.z);

            if (flatVel.magnitude <= launchStopSpeed || _launchedTimer >= maxLaunchedLifetime)
            {
                _isLaunched = false;
                _launcher = null;
            }

            return;
        }

       if (_holder == null)
        {
            isCollectingSnow = false;

            // Don't melt if already despawning or currently being reeled in by HookShot
            if (_consumed || !IsSpawned || _rb.isKinematic) return;

            float meltThreshold = Mathf.Lerp(minSize, maxSize, meltBelowProgress);
            if (networkSize.Value < meltThreshold)
            {
                _unattendedTimer += Time.fixedDeltaTime;
                if (_unattendedTimer >= unattendedMeltDelay)
                {
                    float shrunkSize = networkSize.Value - meltRate * Time.fixedDeltaTime;
                    if (shrunkSize <= despawnSize)
                    {
                        _consumed = true;
                        NetworkObject.Despawn(true);
                    }
                    else
                    {
                        networkSize.Value = shrunkSize;
                    }
                }
            }
            else
            {
                _unattendedTimer = 0f;
            }

            return;
        }

        // if new snowball, hold it at hand height while the player aims
        if (_holdMode == HoldMode.Fresh)
        {
            Vector3 freshPos = _holder.transform.position + _holder.transform.forward * freshHoldDistance;
            freshPos.y = _holder.transform.position.y + freshHoldHeight;

            _rb.MovePosition(Vector3.Lerp(_rb.position, freshPos, followSmoothSpeed * Time.fixedDeltaTime));
            _rb.linearVelocity = Vector3.zero;
            _lastPosition = freshPos;
            isCollectingSnow = false;
            return;
        }

        // Position snowball directly in front of player (scales out as the ball grows)
        float radius = networkSize.Value * 0.5f;
        float distanceInFront = radius + holdDistancePadding;

        Vector3 targetPos = _holder.transform.position + (_holder.transform.forward * distanceInFront);
        float refY = Mathf.Max(_rb.position.y, _holder.transform.position.y);
        targetPos.y = GetGroundY(targetPos, radius, refY) + radius + 0.005f;
        //Debug.Log($"Ball moved to y={targetPos.y} (ground at {GetGroundY(targetPos, radius)} + radius {radius})");

        Vector3 nextPos = Vector3.Lerp(_rb.position, targetPos, followSmoothSpeed * Time.fixedDeltaTime);
        Vector3 frameDisplacement = nextPos - _lastPosition;
        frameDisplacement.y = 0f;

        _rb.MovePosition(nextPos);
        _rb.linearVelocity = Vector3.zero;

        // Visually spin the snowball forward as the player moves
        float distanceMoved = frameDisplacement.magnitude;
        if (distanceMoved > 0.002f)
        {
            Vector3 rollAxis = Vector3.Cross(Vector3.up, frameDisplacement.normalized);
            float angleDegrees = (distanceMoved / Mathf.Max(0.1f, radius)) * Mathf.Rad2Deg;
            _rb.MoveRotation(Quaternion.AngleAxis(angleDegrees, rollAxis) * _rb.rotation);
        }

        _lastPosition = nextPos;

        // Collect snow from the ground only while the player is actively moving the grabbed ball
        if (IsFull || SnowGridManager.Instance == null || distanceMoved <= 0.002f)
        {
            isCollectingSnow = false;
            return;
        }

        float collected = SnowGridManager.Instance.ConsumeSnowAt(
            nextPos,
            snowCollectRate * Time.fixedDeltaTime
        );

        isCollectingSnow = collected > 0f;

        if (isCollectingSnow)
        {
            float newSize = Mathf.Min(maxSize, networkSize.Value + (collected * snowToSizeRatio));
            networkSize.Value = newSize;

            if (newSize >= maxSize && !hasPrintedFull)
            {
                hasPrintedFull = true;
                Debug.Log("I AM FULL");
            }
        }
    }

    // --- SNOWMAN BUILDING ---
    public void MarkConsumed()
    {
        if (IsServer) _consumed = true;
    }

    private void OnCollisionEnter(Collision collision)
    {
        if (IsServer && _isThrown)
        {
            HandleThrownCollision(collision);
            return;
        }

        if (IsServer && _isLaunched)
        {
            HandleLaunchedCollision(collision);
            return;
        }

        TryBuildSnowmanWith(collision);
    }
    
    private void OnCollisionStay(Collision collision) => TryBuildSnowmanWith(collision);   // balls may already touch when they become full

    private void TryBuildSnowmanWith(Collision collision)
    {
        if (!IsServer || _consumed) return;
        if (!collision.gameObject.TryGetComponent<Snowball>(out var other)) return;

        // Both balls get this callback: only the one with the lower id handles it
        if (NetworkObjectId > other.NetworkObjectId) return;

        SnowmanBuilder.TryBuild(this, other, snowmanPrefab);
    }

    // --- HANDLE FUNCTIONS ---
    private void HandleThrownCollision(Collision collision)
    {
        if (_consumed) return;

        // Ignore the player who threw it
        if (collision.gameObject.TryGetComponent<PlayerMovement>(out var hitPlayer))
        {
            if (hitPlayer == _thrower) return;
            hitPlayer.ApplyStunOnServer(throwStunDuration);
        }

        // Break on any solid hit (player, obstacle, other snowball, or ground)
        _consumed = true;
        PlayHitSfxRpc();
        NetworkObject.Despawn(true);
    }

    private void HandleLaunchedCollision(Collision collision)
    {
        if (_consumed || !IsSpawned) return;

        // only react to players, rest is handled by unity physics
        if (!collision.gameObject.TryGetComponent<PlayerMovement>(out var hitPlayer)) return;
        if (hitPlayer == _launcher) return;

        // scale stun duration with snowball size
        float sizeT = Mathf.InverseLerp(minSize, maxSize, networkSize.Value);

        PlayHitSfxRpc();
        _isLaunched = false;
        _launcher = null;

        // too small to stun
        if (sizeT < launchMinStunProgress)
        {
            if (destroySmallOnLaunchHit)
            {
                _consumed = true;
                NetworkObject.Despawn(true);
            } else if (_rb != null)
            {
                _rb.linearVelocity *= 0.25f;
            }
            return;
        }

        // big enough to stun: scale stun from threshold -> maxSize
        float stunT = Mathf.InverseLerp(launchMinStunProgress, 1f, sizeT);
        float stunDuration = Mathf.Lerp(launchMinStunDuration, launchMaxStunDuration, sizeT);
        hitPlayer.ApplyStunOnServer(stunDuration);

        // end hazardous state and dampen bounce
        if (_rb != null) {
            _rb.linearVelocity *= 0.25f;
        }

        // shrink snowball or despawn
        float shrunkSize = networkSize.Value - launchHitSizeLoss;
        if (shrunkSize <= despawnSize)
        {
            _consumed = true;
            NetworkObject.Despawn(true);
        } else
        {
            networkSize.Value = shrunkSize;
            if (shrunkSize < maxSize) hasPrintedFull = false;
        }
    }

    // --- EVENT FUNCTIONS ---

    private void OnSizeChanged(float previousValue, float newValue)
    {
        UpdateVisualScale(newValue);

        if (newValue >= maxSize && !hasPrintedFull)
        {
            hasPrintedFull = true;
            Debug.Log("I AM FULL");
        }
    }

    // --- UPDATE FUNCTIONS ---
    private void UpdateVisualScale(float currentSize)
    {
        transform.localScale = Vector3.one * currentSize;
    }

    /// <summary>
    /// Client-only visual prediction so the holding player doesn't see round-trip lag.
    /// </summary>
    /// <param name="holder"></param>
    /// <param name="isFresh"></param>
    public void UpdateLocalHolderVisual(Transform holder, bool isFresh)
    {
        if (IsServer || holder == null) return;

        bool justStarted = Time.frameCount - _lastLocalVisualFrame > 1;
        _lastLocalVisualFrame = Time.frameCount;

        if (isFresh)
        {
            Vector3 freshPos = holder.position + holder.forward * freshHoldDistance;
            freshPos.y = holder.position.y + freshHoldHeight;
            transform.position = freshPos;
            _lastLocalVisualPos = freshPos;
            _localVisualRot = transform.rotation;
            return;
        }

        float radius = networkSize.Value * 0.5f;
        float distanceInFront = radius + holdDistancePadding;
        Vector3 targetPos = holder.position + holder.forward * distanceInFront;
        targetPos.y = GetGroundY(targetPos, radius, holder.position.y) + radius + 0.005f;

        if (justStarted)
        {
            _lastLocalVisualPos = targetPos;
            _localVisualRot = transform.rotation;
        }

        Vector3 displacement = targetPos - _lastLocalVisualPos;
        displacement.y = 0f;

        float distanceMoved = displacement.magnitude;
        if (distanceMoved > 0.002f)
        {
            Vector3 rollAxis = Vector3.Cross(Vector3.up, displacement.normalized);
            float angleDegrees = (distanceMoved / Mathf.Max(0.1f, radius)) * Mathf.Rad2Deg;
            _localVisualRot = Quaternion.AngleAxis(angleDegrees, rollAxis) * _localVisualRot;
        }

        transform.position = targetPos;
        transform.rotation = _localVisualRot;
        _lastLocalVisualPos = targetPos;
    }

    // --- SOUNDS ---
    [Rpc(SendTo.Everyone)]
    private void PlayThrowSfxRpc() => GameplaySfx.PlaySnowballThrow();

    [Rpc(SendTo.Everyone)]
    private void PlayHitSfxRpc() => GameplaySfx.PlaySnowballHit();

    // --- HELPER FUNCTIONS ---
    private float GetGroundY(Vector3 xzPos, float radius, float referenceY)
    {
        //float startY = Mathf.Max(_rb.position.y, _holder != null ? _holder.transform.position.y : _rb.position.y) + radius + 5f;
        float startY = referenceY + radius + 5f;
        Vector3 rayOrigin = new Vector3(xzPos.x, startY, xzPos.z);

        if (Physics.Raycast(rayOrigin, Vector3.down, out RaycastHit hit, 30f, groundLayers, QueryTriggerInteraction.Ignore))
        {
            return hit.point.y;
        }

        // fallback for no ground underneath (water or hole)
        return referenceY - radius;
    }

    private void OnDrawGizmos()
    {
        if (!showSnowCheckGizmo || !Application.isPlaying) return;

        Gizmos.color = isCollectingSnow ? Color.green : Color.red;
        Vector3 groundPoint = transform.position - Vector3.up * (transform.localScale.y * 0.5f);
        Gizmos.DrawWireSphere(groundPoint, 0.35f);
    }
}