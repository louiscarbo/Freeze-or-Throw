using System;
using Unity.Netcode;
using UnityEngine;

// Host-side rule for turning two snowballs into a snowman. Holds no state: Snowball calls TryBuild
// when two balls touch, and the match listens to OnSnowmanBuilt to give the point.
public static class SnowmanBuilder
{
    // Raised on the host with the client id of the player who built the snowman.
    public static event Action<ulong> OnSnowmanBuilt;

    // Builds a snowman when both balls are full and exactly one of them is being rolled by a
    // player: that player is the builder. Two rolled balls, or two loose balls, build nothing.
    public static bool TryBuild(Snowball first, Snowball second, NetworkObject snowmanPrefab)
    {
        if (first == null || second == null || first == second) return false;
        if (!first.IsServer || !first.IsSpawned || !second.IsSpawned) return false;
        if (first.IsConsumed || second.IsConsumed) return false;
        if (!first.IsFull || !second.IsFull) return false;
        if (first.IsHeld == second.IsHeld) return false;

        if (snowmanPrefab == null)
        {
            Debug.LogWarning("SnowmanBuilder: the Snowball prefab has no Snowman prefab assigned.");
            return false;
        }

        PlayerMovement builder = first.IsHeld ? first.Holder : second.Holder;
        ulong builderId = builder.OwnerClientId;

        first.MarkConsumed();
        second.MarkConsumed();

        Vector3 firstPos = first.transform.position;
        Vector3 secondPos = second.transform.position;
        Vector3 spawnPos = (firstPos + secondPos) * 0.5f;
        spawnPos.y = Mathf.Min(firstPos.y - first.Size * 0.5f, secondPos.y - second.Size * 0.5f);

        // Face the builder
        Vector3 toBuilder = builder.transform.position - spawnPos;
        toBuilder.y = 0f;
        Quaternion spawnRot = toBuilder.sqrMagnitude > 0.0001f ? Quaternion.LookRotation(toBuilder) : Quaternion.identity;

        // Release before despawning so the player isn't left rolling a ball that no longer exists
        builder.ForceReleaseSnowballOnServer();
        first.NetworkObject.Despawn(true);
        second.NetworkObject.Despawn(true);

        NetworkObject snowmanObject = UnityEngine.Object.Instantiate(snowmanPrefab, spawnPos, spawnRot);
        snowmanObject.Spawn(true);
        if (snowmanObject.TryGetComponent<Snowman>(out var snowman))
        {
            snowman.SetOwner(builderId);
        }

        OnSnowmanBuilt?.Invoke(builderId);
        return true;
    }
}
