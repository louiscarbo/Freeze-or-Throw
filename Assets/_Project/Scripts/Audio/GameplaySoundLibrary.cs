using UnityEngine;

namespace FreezeOrThrow.Audio
{
    [CreateAssetMenu(menuName = "Freeze or Throw/Gameplay Sound Library")]
    public class GameplaySoundLibrary : ScriptableObject
    {
        [Header("Stun / Dizzy")]
        public AudioClip stunImpact;
        public AudioClip dizzyLoop;

        [Header("Snowball")]
        public AudioClip snowballCreate;
        public AudioClip snowballGrab;
        public AudioClip snowballThrow;
        public AudioClip snowballHit;

        [Header("Scarf (grappling hook)")]
        public AudioClip scarfLatch;   // the scarf catches a pole or a snowball
    }
}