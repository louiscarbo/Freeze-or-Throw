using System;
using Unity.Netcode;
using UnityEngine;

// A built snowman. The host spawns it through SnowmanBuilder; SnowmanPopIn on the same prefab
// plays the build animation on every screen when it appears.
public class Snowman : NetworkBehaviour
{
    public const ulong NoOwner = ulong.MaxValue;

    // The client id of the player the snowman counts for. This is the scoring owner, not the
    // netcode owner (the host owns every snowman's NetworkObject).
    private readonly NetworkVariable<ulong> _ownerId = new NetworkVariable<ulong>(
        NoOwner,
        NetworkVariableReadPermission.Everyone,
        NetworkVariableWritePermission.Server
    );

    public ulong OwnerId => _ownerId.Value;
    public bool HasOwner => _ownerId.Value != NoOwner;

    // Raised on every machine with (previousOwnerId, newOwnerId), for visuals such as a scarf colour.
    public event Action<ulong, ulong> OwnerChanged;

    public override void OnNetworkSpawn()
    {
        _ownerId.OnValueChanged += HandleOwnerChanged;
    }

    public override void OnNetworkDespawn()
    {
        _ownerId.OnValueChanged -= HandleOwnerChanged;
    }

    // Host only (power-ups such as a steal call this).
    public void SetOwner(ulong ownerId)
    {
        if (!IsServer) return;
        _ownerId.Value = ownerId;
    }

    // Host only: removes the snowman for every player.
    public void Destroy()
    {
        if (!IsServer || !IsSpawned) return;
        NetworkObject.Despawn(true);
    }

    private void HandleOwnerChanged(ulong previousOwnerId, ulong newOwnerId)
    {
        OwnerChanged?.Invoke(previousOwnerId, newOwnerId);
    }
}
