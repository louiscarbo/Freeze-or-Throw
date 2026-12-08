using FreezeOrThrow.Networking;
using UnityEngine;

// Paints the snowman's scarf in the colour of the player it counts for, and repaints it when the
// owner changes (a steal power-up). Runs on every machine from the synced Snowman.OwnerId.
[RequireComponent(typeof(Snowman))]
public class SnowmanScarfColour : MonoBehaviour
{
    [SerializeField] Renderer[] scarfRenderers;

    // Same palette as PlayerColourTint, by player slot: red, blue, green, yellow.
    [SerializeField] Color[] slotColours =
    {
        new Color32(0xC9, 0x46, 0x3D, 0xFF),
        new Color32(0x3E, 0x5B, 0xA9, 0xFF),
        new Color32(0x4E, 0x9A, 0x5B, 0xFF),
        new Color32(0xE8, 0xB6, 0x3A, 0xFF),
    };

    static readonly int BaseColourProperty = Shader.PropertyToID("_BaseColor");

    Snowman snowman;
    PlayerList playerList;
    MaterialPropertyBlock propertyBlock;

    void Awake()
    {
        snowman = GetComponent<Snowman>();
        propertyBlock = new MaterialPropertyBlock();
        snowman.OwnerChanged += HandleOwnerChanged;
    }

    void Start()
    {
        playerList = FindFirstObjectByType<PlayerList>();
        if (playerList != null)
        {
            playerList.PlayersChanged += ApplyOwnerColour;
        }

        ApplyOwnerColour();
    }

    void OnDestroy()
    {
        snowman.OwnerChanged -= HandleOwnerChanged;
        if (playerList != null)
        {
            playerList.PlayersChanged -= ApplyOwnerColour;
        }
    }

    void HandleOwnerChanged(ulong previousOwnerId, ulong newOwnerId)
    {
        ApplyOwnerColour();
    }

    void ApplyOwnerColour()
    {
        // No owner yet: keep the material's own colour.
        if (!snowman.HasOwner || slotColours.Length == 0)
        {
            return;
        }

        int playerSlot = playerList != null && playerList.IsSpawned ? playerList.SlotOf(snowman.OwnerId) : -1;
        if (playerSlot < 0)
        {
            // Same fallback as PlayerColourTint when there is no PlayerList.
            playerSlot = (int)(snowman.OwnerId % (ulong)slotColours.Length);
        }

        Color colour = slotColours[playerSlot % slotColours.Length];
        foreach (Renderer scarfRenderer in scarfRenderers)
        {
            scarfRenderer.GetPropertyBlock(propertyBlock);
            propertyBlock.SetColor(BaseColourProperty, colour);
            scarfRenderer.SetPropertyBlock(propertyBlock);
        }
    }
}
