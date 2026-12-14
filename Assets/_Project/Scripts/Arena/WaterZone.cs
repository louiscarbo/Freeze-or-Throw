using System.Collections;
using System.Collections.Generic;
using Unity.Netcode;
using UnityEngine;

// The water around the island and the river through it. Put it on the Water object (the IslandWater mesh).
//
// The arena's ground is a big square box that goes on under the water, so nothing physical stops anyone
// from walking on the water. This works out where the water is from the water mesh itself, seen from above:
// - water: the parts of the mesh drawn with the water material (the sea, with the island-shaped hole, and the river);
// - not water: the frozen pond (drawn over the river, with its own material) and the footprint of the bridges.
//
// Players drown through PlayerDrowning, which asks IsWater. On the host, free snowballs that end up in the
// water sink and disappear.
[RequireComponent(typeof(MeshFilter))]
public class WaterZone : MonoBehaviour
{
    [SerializeField] int waterSubmesh = 0;             // drawn with the Water material
    [SerializeField] int[] iceSubmeshes = { 1 };       // the frozen pond (PondIce): walkable, even over the river
    [SerializeField] Transform[] dryAreas;             // bridges: the footprint of every mesh under these is walkable
    [SerializeField] float surfaceMargin = 0.3f;       // something lower than the water height plus this is in it
    [SerializeField] float shoreMargin = 0.4f;         // only in the water once this far from any dry ground

    [Header("Sinking snowballs")]
    [SerializeField] float sinkDepth = 1.5f;
    [SerializeField] float sinkTime = 1f;
    [SerializeField] float snowballCheckInterval = 0.1f;

    public static WaterZone Instance { get; private set; }

    public float Height => transform.position.y;

    // Seen from above (x, z): the edges of the water shape, the pond triangles, the bridge footprints.
    readonly List<Vector4> _waterEdges = new List<Vector4>();
    readonly List<Vector2> _iceTriangles = new List<Vector2>();
    readonly List<(Transform transform, Bounds bounds)> _dryFootprints = new List<(Transform, Bounds)>();
    float _nextSnowballCheck;

    void Awake()
    {
        Instance = this;
        Mesh mesh = GetComponent<MeshFilter>().sharedMesh;
        if (mesh == null || !mesh.isReadable)
        {
            Debug.LogWarning($"{name}: WaterZone needs a readable water mesh; nobody will drown.");
            return;
        }

        Vector3[] vertices = mesh.vertices;
        BuildWaterEdges(mesh, vertices);
        foreach (int submesh in iceSubmeshes)
        {
            if (submesh < 0 || submesh >= mesh.subMeshCount) continue;
            foreach (int index in mesh.GetTriangles(submesh)) _iceTriangles.Add(Flat(transform.TransformPoint(vertices[index])));
        }

        if (dryAreas != null)
        {
            foreach (Transform area in dryAreas)
            {
                if (area == null) continue;
                foreach (MeshFilter filter in area.GetComponentsInChildren<MeshFilter>(true))
                {
                    if (filter.sharedMesh != null) _dryFootprints.Add((filter.transform, filter.sharedMesh.bounds));
                }
            }
        }
    }

    void OnDestroy()
    {
        if (Instance == this) Instance = null;
    }

    // Is this point (seen from above) on the water? Height isn't checked: see IsInWater.
    public bool IsWater(Vector3 point)
    {
        if (_waterEdges.Count == 0) return false;

        foreach (var (footprintTransform, bounds) in _dryFootprints)
        {
            Vector3 local = footprintTransform.InverseTransformPoint(point);
            if (local.x >= bounds.min.x && local.x <= bounds.max.x && local.z >= bounds.min.z && local.z <= bounds.max.z) return false;
        }

        Vector2 flat = Flat(point);
        for (int i = 0; i < _iceTriangles.Count; i += 3)
        {
            if (InTriangle(flat, _iceTriangles[i], _iceTriangles[i + 1], _iceTriangles[i + 2])) return false;
        }

        // Inside the water shape (holes included): a line from the point crosses its edges an odd number of times.
        int crossings = 0;
        foreach (Vector4 edge in _waterEdges)
        {
            if ((edge.y > flat.y) == (edge.w > flat.y)) continue;
            float crossX = edge.x + (flat.y - edge.y) / (edge.w - edge.y) * (edge.z - edge.x);
            if (crossX > flat.x) crossings++;
        }
        return (crossings & 1) == 1;
    }

    // Something whose bottom is at this height and whose middle is at this point is in the water: low enough,
    // and with water all around it, so just stepping over the shoreline isn't enough.
    public bool IsInWater(Vector3 middle, float bottom)
    {
        if (bottom >= Height + surfaceMargin || !IsWater(middle)) return false;
        if (shoreMargin <= 0f) return true;

        for (int i = 0; i < 8; i++)
        {
            float angle = i * Mathf.PI / 4f;
            if (!IsWater(middle + new Vector3(Mathf.Cos(angle), 0f, Mathf.Sin(angle)) * shoreMargin)) return false;
        }
        return true;
    }

    // Host: let a snowball sink and disappear. Nobody can grab it any more.
    public void SinkSnowball(Snowball ball)
    {
        if (ball == null || !ball.IsSpawned || ball.IsConsumed || !ball.IsServer) return;
        ball.MarkConsumed();
        StartCoroutine(SinkThenDespawn(ball));
    }

    // Host: free snowballs pushed or thrown into the water sink.
    void FixedUpdate()
    {
        NetworkManager network = NetworkManager.Singleton;
        if (network == null || !network.IsServer || Time.time < _nextSnowballCheck) return;
        _nextSnowballCheck = Time.time + snowballCheckInterval;

        foreach (Snowball ball in FindObjectsByType<Snowball>(FindObjectsSortMode.None))
        {
            // Held balls are safe; a kinematic one is being moved by something else (a scarf dragging it back).
            if (!ball.IsSpawned || ball.IsHeld || ball.IsConsumed) continue;
            if (ball.TryGetComponent<Rigidbody>(out var body) && body.isKinematic) continue;

            Vector3 centre = ball.transform.position;
            if (IsInWater(centre, centre.y - ball.Size * 0.5f)) SinkSnowball(ball);
        }
    }

    IEnumerator SinkThenDespawn(Snowball ball)
    {
        Rigidbody body = ball.GetComponent<Rigidbody>();
        if (body != null) body.isKinematic = true;
        Vector3 start = ball.transform.position;

        for (float elapsed = 0f; elapsed < sinkTime; elapsed += Time.fixedDeltaTime)
        {
            if (ball == null || !ball.IsSpawned) yield break;
            float t = elapsed / sinkTime;
            Vector3 position = start + Vector3.down * (sinkDepth * t * t);
            if (body != null) body.MovePosition(position);
            else ball.transform.position = position;
            yield return new WaitForFixedUpdate();
        }

        if (ball != null && ball.IsSpawned) ball.NetworkObject.Despawn();
    }

    // Edges used by a single water triangle are the outline of the water (outer edge and holes).
    void BuildWaterEdges(Mesh mesh, Vector3[] vertices)
    {
        // Weld vertices at the same spot, so seams in the mesh don't count as outline.
        var pointIds = new Dictionary<Vector2Int, int>();
        var points = new List<Vector2>();
        int IdOf(int index)
        {
            Vector2 flat = Flat(transform.TransformPoint(vertices[index]));
            var key = new Vector2Int(Mathf.RoundToInt(flat.x * 1000f), Mathf.RoundToInt(flat.y * 1000f));
            if (!pointIds.TryGetValue(key, out int id))
            {
                id = points.Count;
                pointIds[key] = id;
                points.Add(flat);
            }
            return id;
        }

        var edgeUses = new Dictionary<(int, int), int>();
        int[] triangles = mesh.GetTriangles(waterSubmesh);
        for (int t = 0; t < triangles.Length; t += 3)
        {
            for (int e = 0; e < 3; e++)
            {
                int a = IdOf(triangles[t + e]);
                int b = IdOf(triangles[t + (e + 1) % 3]);
                var key = a < b ? (a, b) : (b, a);
                edgeUses.TryGetValue(key, out int uses);
                edgeUses[key] = uses + 1;
            }
        }

        foreach (var pair in edgeUses)
        {
            if (pair.Value != 1) continue;
            Vector2 a = points[pair.Key.Item1];
            Vector2 b = points[pair.Key.Item2];
            _waterEdges.Add(new Vector4(a.x, a.y, b.x, b.y));
        }
    }

    static Vector2 Flat(Vector3 point) => new Vector2(point.x, point.z);

    static bool InTriangle(Vector2 p, Vector2 a, Vector2 b, Vector2 c)
    {
        float d1 = (p.x - b.x) * (a.y - b.y) - (a.x - b.x) * (p.y - b.y);
        float d2 = (p.x - c.x) * (b.y - c.y) - (b.x - c.x) * (p.y - c.y);
        float d3 = (p.x - a.x) * (c.y - a.y) - (c.x - a.x) * (p.y - a.y);
        bool hasNegative = d1 < 0f || d2 < 0f || d3 < 0f;
        bool hasPositive = d1 > 0f || d2 > 0f || d3 > 0f;
        return !(hasNegative && hasPositive);
    }
}
