using FreezeOrThrow.Core;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace FreezeOrThrow.Tutorial
{
    // Whether the current session is the solo tutorial (started from the menu's "Start tutorial" button).
    // The match then has no countdown and no end, and a TutorialDirector guides the player through the
    // controls once the map is loaded. SessionLauncher.Leave ends it.
    public static class TutorialSession
    {
        public static bool IsActive { get; private set; }

        public static void Begin()
        {
            IsActive = true;
        }

        public static void End()
        {
            IsActive = false;
        }

        // Static state survives leaving play mode when domain reload is off: start every run outside the tutorial.
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetOnPlay()
        {
            IsActive = false;
            SceneManager.sceneLoaded -= HandleSceneLoaded;
            SceneManager.sceneLoaded += HandleSceneLoaded;
        }

        // The map is any scene with a match in it.
        static void HandleSceneLoaded(Scene scene, LoadSceneMode loadSceneMode)
        {
            if (!IsActive || Object.FindFirstObjectByType<MatchState>() == null) return;
            if (Object.FindFirstObjectByType<TutorialDirector>() != null) return;

            var director = new GameObject(nameof(TutorialDirector));
            SceneManager.MoveGameObjectToScene(director, scene);
            director.AddComponent<TutorialDirector>();
        }
    }
}
