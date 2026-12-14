using Unity.Netcode;
using Unity.Netcode.Components;
using UnityEngine;

// Walking into the water (see WaterZone) drowns the player: they sink for a moment without control,
// disappear, then come back where they first appeared. A snowball they were holding sinks and is lost.
// Falling far below the water (off the edge of the ground) counts as drowning too.
// Not while swinging around a pole: only once the player lets go over the water.
//
// The owner moves their own player, so the owner notices it, sinks and respawns; the host records it
// (so every machine hides the player at the same time) and takes care of the snowball.
[RequireComponent(typeof(PlayerMovement), typeof(Rigidbody))]
public class PlayerDrowning : NetworkBehaviour
{
    [SerializeField] float sinkDepth = 1.5f;
    [SerializeField] float sinkTime = 1f;              // sinking, still visible
    [SerializeField] float respawnDelay = 2f;          // from falling in to coming back
    [SerializeField] float fallLimit = 5f;             // this far below the water counts as drowned too
    [SerializeField] GameObject visual;                // hidden once under water; PlayerVisual if not set

    readonly NetworkVariable<double> _drownTime = new NetworkVariable<double>(
        double.MinValue / 2,
        NetworkVariableReadPermission.Everyone,
        NetworkVariableWritePermission.Server);

    PlayerMovement _movement;
    HookShot _hookShot;
    Rigidbody _rb;
    Collider _bodyCollider;
    NetworkTransform _networkTransform;

    // Owner only.
    bool _drowning;
    float _drownStartTime;
    Vector3 _sinkFrom;
    bool _spawnRecorded;
    Vector3 _spawnPoint;
    Quaternion _spawnRotation;

    double Now => NetworkManager != null ? NetworkManager.ServerTime.Time : 0d;

    // Drowning players can't move, grab, create or throw the scarf.
    public bool IsDrowning => IsOwner ? _drowning : Now < _drownTime.Value + respawnDelay;

    void Awake()
    {
        _movement = GetComponent<PlayerMovement>();
        _hookShot = GetComponent<HookShot>();
        _rb = GetComponent<Rigidbody>();
        _bodyCollider = GetComponent<Collider>();
        _networkTransform = GetComponent<NetworkTransform>();
        if (visual == null)
        {
            Transform found = transform.Find("PlayerVisual");
            if (found != null) visual = found.gameObject;
        }
    }

    public override void OnNetworkDespawn()
    {
        _drowning = false;
        SetVisible(true);
    }

    // --- OWNER ---
    void FixedUpdate()
    {
        if (!IsOwner || !IsSpawned) return;

        if (!_spawnRecorded)
        {
            _spawnRecorded = true;
            _spawnPoint = _rb.position;
            _spawnRotation = _rb.rotation;
        }

        if (_drowning)
        {
            Sink();
            return;
        }

        WaterZone water = WaterZone.Instance;
        if (water == null || (_hookShot != null && _hookShot.IsSwinging)) return;

        Bounds body = _bodyCollider != null ? _bodyCollider.bounds : new Bounds(_rb.position, Vector3.one);
        bool fellOff = body.max.y < water.Height - fallLimit;
        if (fellOff || water.IsInWater(body.center, body.min.y)) StartDrowning();
    }

    void StartDrowning()
    {
        _drowning = true;
        _drownStartTime = Time.time;
        _sinkFrom = _rb.position;
        _rb.linearVelocity = Vector3.zero;
        _rb.angularVelocity = Vector3.zero;
        _rb.isKinematic = true;
        DrownRpc();
    }

    void Sink()
    {
        float elapsed = Time.time - _drownStartTime;
        if (elapsed >= respawnDelay)
        {
            Respawn();
            return;
        }

        float t = Mathf.Clamp01(elapsed / sinkTime);
        _rb.MovePosition(_sinkFrom + Vector3.down * (sinkDepth * t * t));
    }

    // Back where the player first appeared, without sliding there on other screens.
    void Respawn()
    {
        _drowning = false;
        _rb.isKinematic = false;
        _rb.linearVelocity = Vector3.zero;
        _rb.angularVelocity = Vector3.zero;

        if (_networkTransform != null && IsSpawned) _networkTransform.Teleport(_spawnPoint, _spawnRotation, transform.localScale);
        else transform.SetPositionAndRotation(_spawnPoint, _spawnRotation);
        _rb.position = _spawnPoint;
        _rb.rotation = _spawnRotation;
    }

    // --- HOST ---
    [Rpc(SendTo.Server)]
    void DrownRpc()
    {
        if (Now < _drownTime.Value + respawnDelay) return;
        _drownTime.Value = Now;

        // The ball goes down with the player.
        Snowball ball = _movement.HeldSnowball;
        _movement.ForceReleaseSnowballOnServer();
        if (ball == null) return;

        if (WaterZone.Instance != null) WaterZone.Instance.SinkSnowball(ball);
        else if (ball.IsSpawned) ball.NetworkObject.Despawn();
    }

    // --- VISUAL (every machine) ---
    void Update()
    {
        if (!IsSpawned) return;

        bool underWater = IsOwner
            ? _drowning && Time.time - _drownStartTime >= sinkTime
            : Now >= _drownTime.Value + sinkTime && Now < _drownTime.Value + respawnDelay;
        SetVisible(!underWater);
    }

    void SetVisible(bool visible)
    {
        if (visual != null && visual.activeSelf != visible) visual.SetActive(visible);
    }
}
