using Unity.Netcode;
using UnityEngine;

public class SnowGridManager : NetworkBehaviour
{
    public static SnowGridManager Instance { get; private set; }

    [Header("Grid Settings")]
    [SerializeField] private int gridWidth = 55;
    [SerializeField] private int gridHeight = 55;
    [SerializeField] private float arenaWorldSize = 55f;
    [SerializeField] private float maxSnowPerCell = 10f;

    [Header("Radial Snow Distribution")]
    [Range(0f, 1f)]
    [SerializeField] private float edgeSnowMultiplier = 0.15f;
    [SerializeField] private float falloffSharpness = 1.5f;

    [Header("Global 60-Second Snow Regeneration Loop")]
    [SerializeField] private bool enableAutoRegeneration = true;
    [SerializeField] private float regenLoopInterval = 60.0f; // Triggers a global snow wave every 60 seconds
    [SerializeField] private float regenRatePerSecond = 1.5f; // Smooth refill speed across the whole arena
    [SerializeField] private float networkSyncInterval = 0.15f;

    [Header("Snowfall Models & Particle Sync")]
    [Tooltip("Drag your falling snow GameObjects/models here; they will only appear while snow is regenerating")]
    [SerializeField] private GameObject[] snowfallVisualObjects;

    [Header("Visual Quad Reference")]
    [SerializeField] private MeshRenderer snowQuadRenderer;
    [SerializeField] private Color fullSnowColor = Color.white;
    [SerializeField] private Color emptyGroundColor = new Color(0.25f, 0.35f, 0.45f, 0f);

    private readonly NetworkVariable<bool> _isRegeneratingActive = new NetworkVariable<bool>(
        false,
        NetworkVariableReadPermission.Everyone,
        NetworkVariableWritePermission.Server
    );

    private float[,] _snowGrid;
    private float[,] _initialSnowGrid;

    private Texture2D _snowTexture;
    private Color[] _pixels;
    private bool _textureDirty = false;
    private float _syncTimer = 0f;

    // Global 60-second loop state (Server-side)
    private float _cycleTimer = 0f;
    private bool _isRegenWaveInProgress = false;

    private bool[,] _dirtySyncCells;
    private bool _hasPendingSync = false;

    private void Awake()
    {
        if (Instance != null && Instance != this)
        {
            Destroy(gameObject);
            return;
        }
        Instance = this;

        InitGridAndTexture();
        ApplySnowfallVisualState(false);
    }

    public override void OnNetworkSpawn()
    {
        _isRegeneratingActive.OnValueChanged += OnRegenVisualStateChanged;
        ApplySnowfallVisualState(_isRegeneratingActive.Value);
    }

    public override void OnNetworkDespawn()
    {
        _isRegeneratingActive.OnValueChanged -= OnRegenVisualStateChanged;
    }

    private void OnRegenVisualStateChanged(bool previousValue, bool newValue)
    {
        ApplySnowfallVisualState(newValue);
    }

    private void ApplySnowfallVisualState(bool isRegenerating)
    {
        if (snowfallVisualObjects == null) return;

        foreach (var obj in snowfallVisualObjects)
        {
            if (obj == null) continue;

            obj.SetActive(isRegenerating);

            ParticleSystem[] systems = obj.GetComponentsInChildren<ParticleSystem>(true);
            foreach (var ps in systems)
            {
                if (isRegenerating)
                {
                    if (!ps.isPlaying) ps.Play();
                }
                else
                {
                    ps.Stop(true, ParticleSystemStopBehavior.StopEmitting);
                }
            }
        }
    }

    private void InitGridAndTexture()
    {
        gridWidth = Mathf.Max(1, gridWidth);
        gridHeight = Mathf.Max(1, gridHeight);

        _snowGrid = new float[gridWidth, gridHeight];
        _initialSnowGrid = new float[gridWidth, gridHeight];
        _dirtySyncCells = new bool[gridWidth, gridHeight];

        _snowTexture = new Texture2D(gridWidth, gridHeight, TextureFormat.RGBA32, false)
        {
            filterMode = FilterMode.Bilinear,
            wrapMode = TextureWrapMode.Clamp
        };
        _pixels = new Color[gridWidth * gridHeight];

        Vector2 center = new Vector2((gridWidth - 1) * 0.5f, (gridHeight - 1) * 0.5f);
        float maxRadius = Mathf.Max(center.x, center.y);

        for (int z = 0; z < gridHeight; z++)
        {
            for (int x = 0; x < gridWidth; x++)
            {
                float distNorm = maxRadius > 0f ? Mathf.Clamp01(Vector2.Distance(new Vector2(x, z), center) / maxRadius) : 0f;
                float radialFactor = Mathf.Lerp(1f, edgeSnowMultiplier, Mathf.Pow(distNorm, falloffSharpness));
                float cellCapacity = maxSnowPerCell * radialFactor;

                _initialSnowGrid[x, z] = cellCapacity;
                _snowGrid[x, z] = cellCapacity;

                UpdateCellPixel(x, z);
            }
        }

        _snowTexture.SetPixels(_pixels);
        _snowTexture.Apply();
        _textureDirty = false;

        if (snowQuadRenderer != null)
        {
            snowQuadRenderer.material.mainTexture = _snowTexture;
            snowQuadRenderer.material.SetTexture("_BaseMap", _snowTexture);
        }
    }

    private void Update()
    {
        if (!IsServer) return;

        if (enableAutoRegeneration)
        {
            // Continuously run a 60-second loop timer
            _cycleTimer += Time.deltaTime;
            if (_cycleTimer >= regenLoopInterval)
            {
                _cycleTimer -= regenLoopInterval;
                _isRegenWaveInProgress = true;
            }

            if (_isRegenWaveInProgress)
            {
                bool stillRefilling = RegenerateAllFieldsSimultaneously();
                if (!stillRefilling)
                {
                    _isRegenWaveInProgress = false;
                }
            }
        }
        else
        {
            _isRegenWaveInProgress = false;
        }

        // Sync snowfall animation visibility across Host and Clients
        if (_isRegeneratingActive.Value != _isRegenWaveInProgress)
        {
            _isRegeneratingActive.Value = _isRegenWaveInProgress;
        }

        if (_hasPendingSync)
        {
            _syncTimer += Time.deltaTime;
            if (_syncTimer >= networkSyncInterval)
            {
                _syncTimer = 0f;
                FlushDirtyCellsToClients();
            }
        }
    }

    private void LateUpdate()
    {
        if (_textureDirty && _snowTexture != null)
        {
            _snowTexture.SetPixels(_pixels);
            _snowTexture.Apply();
            _textureDirty = false;
        }
    }

    /// <summary>
    /// Refills every depleted cell across the entire grid simultaneously until all cells are full.
    /// </summary>
    private bool RegenerateAllFieldsSimultaneously()
    {
        float deltaRegen = regenRatePerSecond * Time.deltaTime;
        bool anyCellStillRefilling = false;

        for (int z = 0; z < gridHeight; z++)
        {
            for (int x = 0; x < gridWidth; x++)
            {
                float targetSnow = _initialSnowGrid[x, z];
                float currentSnow = _snowGrid[x, z];

                if (currentSnow >= targetSnow) continue;

                _snowGrid[x, z] = Mathf.MoveTowards(currentSnow, targetSnow, deltaRegen);
                UpdateCellPixel(x, z);

                _dirtySyncCells[x, z] = true;
                _hasPendingSync = true;
                anyCellStillRefilling = true;
            }
        }

        return anyCellStillRefilling;
    }

    public float ConsumeSnowAt(Vector3 worldPos, float requestedAmount)
    {
        if (!IsServer) return 0f;

        if (!WorldToGrid(worldPos, out int cx, out int cz))
            return 0f;

        float totalCollected = 0f;

        for (int dz = -1; dz <= 1; dz++)
        {
            for (int dx = -1; dx <= 1; dx++)
            {
                int gx = cx + dx;
                int gz = cz + dz;

                if (gx < 0 || gx >= gridWidth || gz < 0 || gz >= gridHeight)
                    continue;

                float available = _snowGrid[gx, gz];
                if (available <= 0f) continue;

                float taken = Mathf.Min(available, requestedAmount);
                _snowGrid[gx, gz] -= taken;
                totalCollected += taken;

                UpdateCellPixel(gx, gz);
                _dirtySyncCells[gx, gz] = true;
                _hasPendingSync = true;
            }
        }

        return totalCollected;
    }

    private void FlushDirtyCellsToClients()
    {
        int count = 0;
        for (int z = 0; z < gridHeight; z++)
            for (int x = 0; x < gridWidth; x++)
                if (_dirtySyncCells[x, z]) count++;

        if (count == 0)
        {
            _hasPendingSync = false;
            return;
        }

        int[] indices = new int[count];
        float[] values = new float[count];
        int idx = 0;

        for (int z = 0; z < gridHeight; z++)
        {
            for (int x = 0; x < gridWidth; x++)
            {
                if (_dirtySyncCells[x, z])
                {
                    indices[idx] = z * gridWidth + x;
                    values[idx] = _snowGrid[x, z];
                    _dirtySyncCells[x, z] = false;
                    idx++;
                }
            }
        }

        _hasPendingSync = false;
        UpdateCellsBatchClientRpc(indices, values);
    }

    [ClientRpc]
    private void UpdateCellsBatchClientRpc(int[] flatIndices, float[] newSnowAmounts)
    {
        if (IsServer) return;

        for (int i = 0; i < flatIndices.Length; i++)
        {
            int flat = flatIndices[i];
            int z = flat / gridWidth;
            int x = flat % gridWidth;

            if (x >= 0 && x < gridWidth && z >= 0 && z < gridHeight)
            {
                _snowGrid[x, z] = newSnowAmounts[i];
                UpdateCellPixel(x, z);
            }
        }
    }

    private void UpdateCellPixel(int x, int z)
    {
        float t = Mathf.Clamp01(_snowGrid[x, z] / maxSnowPerCell);
        _pixels[z * gridWidth + x] = Color.Lerp(emptyGroundColor, fullSnowColor, t);
        _textureDirty = true;
    }

    private bool WorldToGrid(Vector3 worldPos, out int gx, out int gz)
    {
        float halfSize = arenaWorldSize * 0.5f;
        float normX = (worldPos.x + halfSize) / arenaWorldSize;
        float normZ = (worldPos.z + halfSize) / arenaWorldSize;

        gx = Mathf.FloorToInt(normX * gridWidth);
        gz = Mathf.FloorToInt(normZ * gridHeight);

        return gx >= 0 && gx < gridWidth && gz >= 0 && gz < gridHeight;
    }
}