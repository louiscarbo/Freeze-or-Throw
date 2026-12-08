using Unity.Netcode;
using Unity.VisualScripting;
using UnityEngine;

[RequireComponent(typeof(SphereCollider), typeof(Rigidbody))]
public class Snowball : NetworkBehaviour
{
    [Header("Size Settings")]
    [SerializeField] private float minSize = 1f;
    [SerializeField] private float maxSize = 5f;
    [SerializeField] private float snowCollectRate = 25f;
    [SerializeField] private float snowToSizeRatio = 0.02f;

    [Header("Follow Settings")]
    [SerializeField] private float holdDistancePadding = 0.75f; // Extra spacing between player and snowball surface
    [SerializeField] private float followSmoothSpeed = 25f;
    [SerializeField] private LayerMask groundLayers;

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
    private bool _consumed = false; // used up in a snowman, waiting to despawn

    public float Size => networkSize.Value;
    public bool IsFull => networkSize.Value >= maxSize;
    public bool IsHeld => _holder != null;
    public PlayerMovement Holder => _holder; // server only
    public bool IsConsumed => _consumed;
    public float HoldDistancePadding => holdDistancePadding;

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

    public bool TryAssignHolder(PlayerMovement player)
    {
        if (!IsServer || _holder != null || player == null) return false;

        _holder = player;
        _lastPosition = transform.position;

        return true;
    }

    public void ReleaseHolder(PlayerMovement player)
    {
        if (!IsServer || _holder != player) return;

        _holder = null;
        isCollectingSnow = false;
        if (_rb != null)
        {
            _rb.linearVelocity = new Vector3(0f, _rb.linearVelocity.y, 0f);
            _rb.angularVelocity = Vector3.zero;
        }
        _lastPosition = transform.position;
    }

    private void FixedUpdate()
    {
        if (!IsServer || _rb == null) return;

        if (_holder == null)
        {
            isCollectingSnow = false;
            return;
        }

        // Position snowball directly in front of player (scales out as the ball grows)
        float radius = networkSize.Value * 0.5f;
        float distanceInFront = radius + holdDistancePadding;

        Vector3 targetPos = _holder.transform.position + (_holder.transform.forward * distanceInFront);
        targetPos.y = GetGroundY(targetPos, radius) + radius + 0.005f;   // rest on the ground plane at y = 0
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

    private void OnCollisionEnter(Collision collision) => TryBuildSnowmanWith(collision);
    private void OnCollisionStay(Collision collision) => TryBuildSnowmanWith(collision);   // balls may already touch when they become full

    private void TryBuildSnowmanWith(Collision collision)
    {
        if (!IsServer || _consumed) return;
        if (!collision.gameObject.TryGetComponent<Snowball>(out var other)) return;

        // Both balls get this callback: only the one with the lower id handles it
        if (NetworkObjectId > other.NetworkObjectId) return;

        SnowmanBuilder.TryBuild(this, other, snowmanPrefab);
    }

    private void OnSizeChanged(float previousValue, float newValue)
    {
        UpdateVisualScale(newValue);

        if (newValue >= maxSize && !hasPrintedFull)
        {
            hasPrintedFull = true;
            Debug.Log("I AM FULL");
        }
    }

    private void UpdateVisualScale(float currentSize)
    {
        transform.localScale = Vector3.one * currentSize;
    }

    // --- HELPER FUNCTIONS ---
    private float GetGroundY(Vector3 xzPos, float radius)
    {
        float startY = Mathf.Max(_rb.position.y, _holder != null ? _holder.transform.position.y : _rb.position.y) + radius + 5f;
        Vector3 rayOrigin = new Vector3(xzPos.x, _rb.position.y + radius, xzPos.z);

        if (Physics.Raycast(rayOrigin, Vector3.down, out RaycastHit hit, 30f, groundLayers, QueryTriggerInteraction.Ignore))
        {
            return hit.point.y;
        }

        // fallback for no ground underneath (water or hole)
        return _rb.position.y - radius;

        // RaycastHit[] hits = Physics.RaycastAll(rayOrigin, Vector3.down, radius * 2f + 3f, ~0, QueryTriggerInteraction.Ignore);

        // float highestGroundY = float.MinValue;
        // Collider highestCollider = null;
        // foreach (var hit in hits)
        // {
        //     if (hit.collider.gameObject == gameObject) continue;
        //     if (_holder != null && hit.collider.gameObject == _holder.gameObject) continue;

        //     if (hit.point.y > highestGroundY)
        //     {
        //         highestGroundY = hit.point.y;
        //         highestCollider = hit.collider;
        //     }
        // }

        // Debug.Log("Highest ground point: " + highestGroundY + " (" + (highestCollider != null ? highestCollider.name : null) + ")");
        // return highestGroundY > float.MinValue ? highestGroundY : _rb.position.y - radius;
    }

    private void OnDrawGizmos()
    {
        if (!showSnowCheckGizmo || !Application.isPlaying) return;

        Gizmos.color = isCollectingSnow ? Color.green : Color.red;
        Vector3 groundPoint = transform.position - Vector3.up * (transform.localScale.y * 0.5f);
        Gizmos.DrawWireSphere(groundPoint, 0.35f);
    }

    // DEPRECATED v

    // private void OnCollisionStay(Collision collision)
    // {
    //     if (!IsServer || _holder != null) return;

    //     if (collision.gameObject.TryGetComponent<PlayerMovement>(out var player) && player.IsRollingSnowball)
    //     {
    //         if (!IsPlayerAlreadyHoldingAnotherBall(player))
    //         {
    //             _holder = player;
    //             _lastPosition = transform.position;
    //         }
    //     }
    // }

    // private void TryFindNearbyGrabber()
    // {
    //     float radius = networkSize.Value * 0.5f;
    //     Collider[] hits = Physics.OverlapSphere(transform.position, radius + grabRange);

    //     float closestDist = float.MaxValue;
    //     PlayerMovement bestPlayer = null;

    //     foreach (var hit in hits)
    //     {
    //         if (hit.TryGetComponent<PlayerMovement>(out var player) && player.IsRollingSnowball)
    //         {
    //             // Make sure this player isn't already holding a different snowball
    //             if (IsPlayerAlreadyHoldingAnotherBall(player)) continue;

    //             float dist = Vector3.Distance(transform.position, player.transform.position);
    //             if (dist < closestDist)
    //             {
    //                 closestDist = dist;
    //                 bestPlayer = player;
    //             }
    //         }
    //     }

    //     if (bestPlayer != null)
    //     {
    //         _holder = bestPlayer;
    //         _lastPosition = transform.position;
    //     }
    // }

    // private bool IsPlayerAlreadyHoldingAnotherBall(PlayerMovement player)
    // {
    //     Snowball[] allBalls = FindObjectsByType<Snowball>(FindObjectsSortMode.None);
    //     foreach (var ball in allBalls)
    //     {
    //         if (ball != this && ball._holder == player)
    //         {
    //             return true;
    //         }
    //     }
    //     return false;
    // }
}