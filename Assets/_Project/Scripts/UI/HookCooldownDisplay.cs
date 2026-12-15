using UnityEngine;
using UnityEngine.UI;

// Grappling hook cooldown, top left of the screen, for the local player only: a donut that fills up
// clockwise as the scarf recharges, with a scarf icon in the middle. Dim while recharging, bright with
// a little pop when the scarf is ready again.
//
// HookShot creates it for its owner. It builds its own canvas and draws the donut itself, so it works in
// any scene and needs no prefab.
public class HookCooldownDisplay : MonoBehaviour
{
    const float Size = 84f;                    // donut diameter, in reference pixels (the UI is 1512 x 982)
    const float Margin = 28f;                  // from the top-left corner
    const float RingThickness = 0.2f;          // fraction of the radius
    const float IconSize = 0.55f;              // fraction of the donut
    const float PopLength = 0.25f;
    const float PopGrowth = 0.18f;
    const int TextureSize = 128;

    static readonly Color BackdropColour = new Color(0.08f, 0.12f, 0.2f, 0.55f);
    static readonly Color TrackColour = new Color(1f, 1f, 1f, 0.18f);
    static readonly Color FillColour = new Color(0.62f, 0.88f, 1f, 1f);   // icy blue
    static readonly Color IconReadyColour = Color.white;
    static readonly Color IconWaitingColour = new Color(1f, 1f, 1f, 0.35f);

    HookShot _hook;
    Canvas _canvas;
    FreezeOrThrow.Core.MatchState _match;   // hidden once the match is over (rankings screen)
    float _nextMatchSearch;
    RectTransform _donut;
    Image _fill;
    Image _icon;
    bool _wasReady = true;
    float _popTime = -1f;

    public static HookCooldownDisplay Create(HookShot hook, Sprite icon)
    {
        var root = new GameObject("HookCooldownDisplay");
        var display = root.AddComponent<HookCooldownDisplay>();
        display._hook = hook;
        display.Build(icon);
        return display;
    }

    void Build(Sprite iconSprite)
    {
        _canvas = gameObject.AddComponent<Canvas>();
        _canvas.renderMode = RenderMode.ScreenSpaceOverlay;
        _canvas.sortingOrder = 10;
        var scaler = gameObject.AddComponent<CanvasScaler>();
        scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;   // same scaling as the rest of the UI
        scaler.referenceResolution = new Vector2(1512f, 982f);
        scaler.matchWidthOrHeight = 1f;

        _donut = new GameObject("Donut", typeof(RectTransform)).GetComponent<RectTransform>();
        _donut.SetParent(transform, false);
        _donut.anchorMin = _donut.anchorMax = new Vector2(0f, 1f);
        _donut.pivot = new Vector2(0.5f, 0.5f);
        _donut.sizeDelta = new Vector2(Size, Size);
        _donut.anchoredPosition = new Vector2(Margin + Size * 0.5f, -(Margin + Size * 0.5f));

        Sprite disc = MakeRingSprite(0f);
        Sprite ring = MakeRingSprite(1f - RingThickness);

        AddImage("Backdrop", disc, BackdropColour, 1f);
        AddImage("Track", ring, TrackColour, 1f);

        _fill = AddImage("Fill", ring, FillColour, 1f);
        _fill.type = Image.Type.Filled;
        _fill.fillMethod = Image.FillMethod.Radial360;
        _fill.fillOrigin = (int)Image.Origin360.Top;
        _fill.fillClockwise = true;

        if (iconSprite != null)
        {
            _icon = AddImage("Icon", iconSprite, IconReadyColour, IconSize);
            _icon.preserveAspect = true;
        }
    }

    void Update()
    {
        if (_hook == null)
        {
            Destroy(gameObject);
            return;
        }

        // No donut on the final screen. Scenes without a match (sandboxes) always show it.
        if (_match == null && Time.unscaledTime >= _nextMatchSearch)
        {
            _nextMatchSearch = Time.unscaledTime + 1f;
            _match = FindFirstObjectByType<FreezeOrThrow.Core.MatchState>();
        }
        bool matchOver = _match != null && _match.HasEnded;
        if (_canvas.enabled == matchOver) _canvas.enabled = !matchOver;
        if (matchOver) return;

        float cooldown = Mathf.Max(0.01f, _hook.Cooldown);
        float remaining = _hook.CooldownRemaining;
        bool ready = remaining <= 0f;

        _fill.fillAmount = 1f - Mathf.Clamp01(remaining / cooldown);
        if (_icon != null) _icon.color = ready ? IconReadyColour : IconWaitingColour;

        if (ready && !_wasReady) _popTime = Time.time;
        _wasReady = ready;

        float growth = 0f;
        if (_popTime >= 0f && Time.time - _popTime < PopLength)
        {
            growth = PopGrowth * Mathf.Sin((Time.time - _popTime) / PopLength * Mathf.PI);
        }
        _donut.localScale = Vector3.one * (1f + growth);
    }

    Image AddImage(string name, Sprite sprite, Color colour, float sizeFraction)
    {
        var rect = new GameObject(name, typeof(RectTransform)).GetComponent<RectTransform>();
        rect.SetParent(_donut, false);
        rect.anchorMin = rect.anchorMax = new Vector2(0.5f, 0.5f);
        rect.sizeDelta = new Vector2(Size, Size) * sizeFraction;

        var image = rect.gameObject.AddComponent<Image>();
        image.sprite = sprite;
        image.color = colour;
        image.raycastTarget = false;
        return image;
    }

    // A white ring from innerFraction of the radius to the edge (0 makes a full disc), with soft edges.
    static Sprite MakeRingSprite(float innerFraction)
    {
        var texture = new Texture2D(TextureSize, TextureSize, TextureFormat.RGBA32, false)
        {
            wrapMode = TextureWrapMode.Clamp,
            filterMode = FilterMode.Bilinear,
        };

        float centre = (TextureSize - 1) * 0.5f;
        float outer = TextureSize * 0.5f - 1f;
        float inner = outer * innerFraction;
        var pixels = new Color32[TextureSize * TextureSize];
        for (int y = 0; y < TextureSize; y++)
        {
            for (int x = 0; x < TextureSize; x++)
            {
                float distance = Mathf.Sqrt((x - centre) * (x - centre) + (y - centre) * (y - centre));
                float alpha = Mathf.Clamp01(outer - distance + 0.5f);
                if (innerFraction > 0f) alpha *= Mathf.Clamp01(distance - inner + 0.5f);
                pixels[y * TextureSize + x] = new Color32(255, 255, 255, (byte)(alpha * 255f));
            }
        }
        texture.SetPixels32(pixels);
        texture.Apply();

        return Sprite.Create(texture, new Rect(0, 0, TextureSize, TextureSize), new Vector2(0.5f, 0.5f), 100f);
    }
}
