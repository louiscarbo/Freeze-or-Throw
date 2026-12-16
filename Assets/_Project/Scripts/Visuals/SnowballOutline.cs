using UnityEngine;

namespace FreezeOrThrow.Visuals
{
    public class SnowballOutline : MonoBehaviour
    {
        [SerializeField] Snowball snowball;
        [SerializeField] Renderer outlineRenderer;
        [SerializeField] float baseThickness = 0.1f;
        [SerializeField] float pulseThickness = 0.04f;
        [SerializeField] float pulseSpeed = 4f;

        void Update()
        {
            bool isFull = snowball.IsFull;
            outlineRenderer.enabled = isFull;
            if (!isFull)
            {
                return;
            }
            float pulse = (Mathf.Sin(Time.time * pulseSpeed) + 1f) * 0.5f;
            outlineRenderer.transform.localScale = Vector3.one * (1f + baseThickness + pulseThickness * pulse);
        }
    }
}
