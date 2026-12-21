using FreezeOrThrow.Core;
using FreezeOrThrow.Networking;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.InputSystem;

namespace FreezeOrThrow.UI
{
    public class InGamePauseMenu : MonoBehaviour
    {
        [SerializeField] MatchState matchState;
        [SerializeField] GameObject optionsPanel;
        [SerializeField] Button leaveButton;

        public static bool IsOpen { get; private set; }

        void Awake()
        {
            if (optionsPanel != null)
            {
                optionsPanel.SetActive(false);
            }

            if (leaveButton != null)
            {
                leaveButton.onClick.AddListener(LeaveMatch);
            }

            IsOpen = false;
        }

        void Oestroy()
        {
            if (leaveButton != null)
            {
                leaveButton.onClick.RemoveListener(LeaveMatch);
            }

            IsOpen = false;
        }

        void Update()
        {
            if (optionsPanel == null)
            {
                IsOpen = false;
                return;
            }

            // close automatically if match finishes
            if (matchState != null && matchState.HasEnded)
            {
                if (optionsPanel.activeSelf)
                {
                    optionsPanel.SetActive(false);
                }

                IsOpen = false;
                return;
            }

            // regular open / close
            Keyboard keyboard = Keyboard.current;
            if (keyboard != null && keyboard.escapeKey.wasPressedThisFrame)
            {
                optionsPanel.SetActive(!optionsPanel.activeSelf);
            }

            IsOpen = optionsPanel.activeSelf;
        }

        void LeaveMatch()
        {
            IsOpen = false;
            SessionLauncher.Leave();
        }
    }
}