using TMPro;
using Unity.Netcode;
using UnityEngine;

namespace FreezeOrThrow.Tutorial
{
    // What the tutorial needs from the project: the look of its panels and buttons (same art as the menus)
    // and the props it brings in when a step needs them. Loaded from a Resources folder.
    [CreateAssetMenu(menuName = "Freeze or Throw/Tutorial Library", fileName = "TutorialLibrary")]
    public class TutorialLibrary : ScriptableObject
    {
        public const string ResourceName = "TutorialLibrary";

        [System.Serializable]
        public class ButtonLook
        {
            public Sprite normal;
            public Sprite hover;
            public Sprite pressed;
            public Material labelMaterial;   // the label's shadow matches the button colour
            // The art has a shadow around it: like the menus, it's drawn this much bigger than the button
            // and moved down by artDrop (felt buttons: 68 x 76 and 16, wooden ones: 48 x 56 and 12).
            public Vector2 artPadding;
            public float artDrop;
        }

        [Header("Fonts")]
        public TMP_FontAsset titleFont;
        public TMP_FontAsset bodyFont;

        [Header("Panels and buttons")]
        public Sprite panelSprite;
        public Vector2 panelArtPadding = new Vector2(80f, 56f);   // same as the menus' dialogs
        public float panelArtDrop = 12f;
        public ButtonLook greenButton;
        public ButtonLook redButton;
        public ButtonLook woodButton;

        [Header("Icons")]
        public Sprite exitIcon;   // a door with an arrow
        public Sprite backIcon;

        [Header("Props, brought in when a step needs them")]
        public GameObject polePrefab;       // step 6: a slalom pole to swing around
        public NetworkObject dummyPrefab;   // step 7: the network player prefab, with its controls switched off
    }
}
