using FreezeOrThrow.Core;
using FreezeOrThrow.Networking;
using Unity.Netcode;
using UnityEngine;

namespace FreezeOrThrow.UI
{
    public class GameScreens : MonoBehaviour
    {
        [SerializeField] MatchState matchState;
        [SerializeField] GameObject countdownPanel;
        [SerializeField] GameObject hudPanel;
        [SerializeField] GameObject rankingsPanel;

        bool matchEnded;
        bool wasConnected;
        bool leaving;

        void Update()
        {
            if (leaving)
            {
                return;
            }

            if (matchState != null && matchState.HasEnded)
            {
                matchEnded = true;
            }

            // If the host disconnects before the match finishes, return clients to the menu
            if (!matchEnded && HasLostConnection())
            {
                leaving = true;
                SessionLauncher.Leave();
                return;
            }

            bool spawned = matchState != null && matchState.IsSpawned;
            SetShown(countdownPanel, !matchEnded && spawned && !matchState.HasStarted);
            SetShown(hudPanel, !matchEnded && spawned && matchState.IsPlaying);
            SetShown(rankingsPanel, matchEnded);
        }

        bool HasLostConnection()
        {
            NetworkManager networkManager = NetworkManager.Singleton;
            if (networkManager == null)
            {
                return false;
            }

            if (!networkManager.IsListening)
            {
                return true;
            }

            if (networkManager.IsConnectedClient)
            {
                wasConnected = true;
                return false;
            }

            return wasConnected;
        }

        void SetShown(GameObject panel, bool shouldBeActive)
        {
            if (panel.activeSelf != shouldBeActive)
            {
                panel.SetActive(shouldBeActive);
            }
        }
    }
}