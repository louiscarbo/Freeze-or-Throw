using FreezeOrThrow.Networking;
using FreezeOrThrow.Tutorial;
using UnityEngine;
using UnityEngine.UI;

namespace FreezeOrThrow.UI
{
    /// <summary>The first screen of the Menu scene.</summary>
    public class HomeScreen : MonoBehaviour
    {
        [SerializeField] Button startButton;
        [SerializeField] Button joinButton;
        [SerializeField] Button tutorialButton;
        [SerializeField] string tutorialSceneName = "Tutorial";
        [SerializeField] Button optionsButton;
        [SerializeField] Button exitButton;
        [SerializeField] ExitDialog exitDialog;
        [SerializeField] MenuScreens menuScreens;

        void Awake()
        {
            startButton.onClick.AddListener(StartGame);
            joinButton.onClick.AddListener(OpenJoin);
            if (tutorialButton != null) tutorialButton.onClick.AddListener(StartTutorial);
            optionsButton.onClick.AddListener(OpenOptions);
            exitButton.onClick.AddListener(exitDialog.Open);
        }

        void StartGame()
        {
            if (SessionLauncher.Host())
            {
                menuScreens.ShowLobby();
            }
        }

        // A match on our own, straight onto the map (no lobby), with the tutorial guiding the player.
        void StartTutorial()
        {
            TutorialSession.Begin();
            if (SessionLauncher.Host())
            {
                SessionLauncher.StartMatch(tutorialSceneName);
            }
            else
            {
                TutorialSession.End();
            }
        }

        void OpenJoin()
        {
            menuScreens.ShowJoin();
        }

        void OpenOptions()
        {
            menuScreens.ShowOptions();
        }
    }
}
