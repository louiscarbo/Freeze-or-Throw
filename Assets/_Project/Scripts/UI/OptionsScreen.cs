using FreezeOrThrow.Core;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace FreezeOrThrow.UI
{
    public class OptionsScreen : MonoBehaviour
    {
        [SerializeField] Slider musicSlider;
        [SerializeField] Slider soundEffectsSlider;
        [SerializeField] TMP_Text musicValueText;
        [SerializeField] TMP_Text soundEffectsValueText;
        [SerializeField] Button fullscreenButton;
        [SerializeField] Button windowedButton;
        [SerializeField] RectTransform windowModeSelector;
        [SerializeField] TMP_Text fullscreenLabel;
        [SerializeField] TMP_Text windowedLabel;
        [SerializeField] Image fullscreenIcon;
        [SerializeField] Image windowedIcon;
        [SerializeField] Color selectedColor = Color.white;
        [SerializeField] Color unselectedColor = Color.gray;
        [SerializeField] Material selectedLabelMaterial;
        [SerializeField] Material unselectedLabelMaterial;
        [SerializeField] Button backButton;
        [SerializeField] MenuScreens menuScreens;

        bool HasDisplayControls => fullscreenButton != null && windowedButton != null && windowModeSelector != null;

        void OnEnable()
        {
            musicSlider.SetValueWithoutNotify(Settings.MusicVolume);
            soundEffectsSlider.SetValueWithoutNotify(Settings.SoundEffectsVolume);
            ShowPercentage(musicValueText, musicSlider.value);
            ShowPercentage(soundEffectsValueText, soundEffectsSlider.value);

            musicSlider.onValueChanged.AddListener(ChangeMusicVolume);
            soundEffectsSlider.onValueChanged.AddListener(ChangeSoundEffectsVolume);

            if (HasDisplayControls)
            {
                ShowWindowMode(Screen.fullScreen);
                fullscreenButton.onClick.AddListener(ChooseFullscreen);
                windowedButton.onClick.AddListener(ChooseWindowed);
            }

            if (backButton != null)
            {
                backButton.onClick.AddListener(GoBack);
            }
        }

        void OnDisable()
        {
            musicSlider.onValueChanged.RemoveListener(ChangeMusicVolume);
            soundEffectsSlider.onValueChanged.RemoveListener(ChangeSoundEffectsVolume);
            
            if (HasDisplayControls)
            {
                fullscreenButton.onClick.RemoveListener(ChooseFullscreen);
                windowedButton.onClick.RemoveListener(ChooseWindowed);
            }

            if (backButton != null)
            {
                backButton.onClick.RemoveListener(GoBack);
            }
        }

        void ChangeMusicVolume(float volume)
        {
            Settings.MusicVolume = volume;
            ShowPercentage(musicValueText, volume);
        }

        void ChangeSoundEffectsVolume(float volume)
        {
            Settings.SoundEffectsVolume = volume;
            ShowPercentage(soundEffectsValueText, volume);
        }

        void ChooseFullscreen()
        {
            Screen.fullScreen = true;
            ShowWindowMode(true);
        }

        void ChooseWindowed()
        {
            Screen.fullScreen = false;
            ShowWindowMode(false);
        }

        void GoBack()
        {
            if (menuScreens != null)
            {
                menuScreens.ShowHome();
            } else
            {
                gameObject.SetActive(false);
            }
        }

        void ShowPercentage(TMP_Text valueText, float volume)
        {
            valueText.text = Mathf.RoundToInt(volume * 100f) + "%";
        }

        void ShowWindowMode(bool fullscreen)
        {
            if (!HasDisplayControls) return;

            var chosenSegment = (RectTransform)(fullscreen ? fullscreenButton : windowedButton).transform;
            windowModeSelector.anchoredPosition = chosenSegment.anchoredPosition;
            ShowSegment(fullscreenLabel, fullscreenIcon, fullscreen);
            ShowSegment(windowedLabel, windowedIcon, !fullscreen);
        }

        void ShowSegment(TMP_Text label, Image icon, bool selected)
        {
            if (label != null)
            {
                label.color = selected ? selectedColor : unselectedColor;
                label.fontSharedMaterial = selected ? selectedLabelMaterial : unselectedLabelMaterial;
            }

            if (icon != null) {
                icon.color = selected ? selectedColor : unselectedColor;
            }
        }
    }
}