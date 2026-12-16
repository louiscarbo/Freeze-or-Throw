using System.Collections.Generic;
using FreezeOrThrow.Core;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace FreezeOrThrow.Audio
{
    public class GameplaySfx : MonoBehaviour
    {
        const string LibraryResourceName = "GameplaySoundLibrary";

        static GameplaySfx instance;

        GameplaySoundLibrary library;
        AudioSource oneShotSource;
        readonly Dictionary<ulong, AudioSource> dizzyLoops = new Dictionary<ulong, AudioSource>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void CreatePlayer()
        {
            GameplaySoundLibrary loadedLibrary = Resources.Load<GameplaySoundLibrary>(LibraryResourceName);
            if (loadedLibrary == null)
            {
                Debug.LogWarning($"No {LibraryResourceName} found in a Resources folder, gameplay SFX are off.");
                return;
            }

            var playerObject = new GameObject(nameof(GameplaySfx));
            DontDestroyOnLoad(playerObject);
            instance = playerObject.AddComponent<GameplaySfx>();
            instance.library = loadedLibrary;
        }

        void Awake()
        {
            oneShotSource = gameObject.AddComponent<AudioSource>();
            oneShotSource.playOnAwake = false;
            oneShotSource.spatialBlend = 0f;
            SceneManager.sceneLoaded += HandleSceneLoaded;
        }

        void OnDestroy()
        {
            SceneManager.sceneLoaded -= HandleSceneLoaded;
            if (instance == this)
            {
                instance = null;
            }
        }

        void Update()
        {
            if (dizzyLoops.Count == 0) return;

            float volume = Settings.SoundEffectsVolume;
            foreach (AudioSource loopSource in dizzyLoops.Values)
            {
                loopSource.volume = volume;
            }
        }

        void HandleSceneLoaded(Scene scene, LoadSceneMode mode)
        {
            StopAllLoops();
        }

        void StopAllLoops()
        {
            foreach (AudioSource loopSource in dizzyLoops.Values)
            {
                if (loopSource != null)
                {
                    loopSource.Stop();
                    Destroy(loopSource);
                }
            }
            dizzyLoops.Clear();
        }

        // --- PUBLIC STATIC API ---
        public static void SetDizzy(ulong playerNetId, bool isDizzy)
        {
            if (instance == null || instance.library == null) return;

            if (isDizzy)
            {
                PlayClip(instance.library.stunImpact);

                if (instance.library.dizzyLoop == null || instance.dizzyLoops.ContainsKey(playerNetId))
                {
                    return;
                }

                AudioSource loopSource = instance.gameObject.AddComponent<AudioSource>();
                loopSource.playOnAwake = false;
                loopSource.loop = true;
                loopSource.spatialBlend = 0f;
                loopSource.clip = instance.library.dizzyLoop;
                loopSource.volume = Settings.SoundEffectsVolume;
                loopSource.Play();
                instance.dizzyLoops[playerNetId] = loopSource;
            }
            else if (instance.dizzyLoops.TryGetValue(playerNetId, out AudioSource loopSource))
            {
                if (loopSource != null)
                {
                    loopSource.Stop();
                    Destroy(loopSource);
                }
                instance.dizzyLoops.Remove(playerNetId);
            }
        }

        public static void PlaySnowballCreate() => PlayClip(instance?.library?.snowballCreate);
        public static void PlaySnowballGrab() => PlayClip(instance?.library?.snowballGrab);
        public static void PlaySnowballThrow() => PlayClip(instance?.library?.snowballThrow);
        public static void PlaySnowballHit() => PlayClip(instance?.library?.snowballHit);
        public static void PlayScarfLatch() => PlayClip(instance?.library?.scarfLatch);

        public static void PlayClip(AudioClip clip, float volumeScale = 1f)
        {
            if (instance == null || clip == null) return;
            instance.oneShotSource.PlayOneShot(clip, Settings.SoundEffectsVolume * volumeScale);
        }
    }
}