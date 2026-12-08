using System;
using UnityEngine;
using Vector2 = UnityEngine.Vector2;
using Vector3 = UnityEngine.Vector3;

public class PlayerAimController : MonoBehaviour
{
    [Header("Reticle Visual")]
    [SerializeField] private Transform reticleVisual;
    [SerializeField] private float reticleYOffset = 0.08f;

    [Header("Mouse Takeover")]
    [SerializeField] private float mouseMoveDeadzonePixels = 12f;

    private PlayerInputHandler _inputHandler;
    private Camera _mainCam;

    private float _maxRange;
    private Vector2 _mouseStartPos;
    private bool _usingManualMouse;

    public bool IsAiming { get; private set; }
    public Transform LockedTarget { get; private set; }
    public Vector3 AimPoint { get; private set; }
    public Vector3 AimDirection { get; private set; }

    public void Awake()
    {
        _inputHandler = GetComponent<PlayerInputHandler>();
        if (reticleVisual != null)
        {
            reticleVisual.gameObject.SetActive(false);
        }
    }

    private void Update()
    {
        if (!IsAiming) return;
        UpdateAim();
    }
    

    /// <summary>
    /// Starts aiming. Optionally snaps to a default target until the player moves the mouse.
    /// </summary>
    /// <param name="maxRange"></param>
    /// <param name="defaultTarget"></param>
    public void BeginAiming(float maxRange, Transform defaultTarget = null)
    {
        _maxRange = maxRange;
        _mainCam = Camera.main;
        _mouseStartPos = _inputHandler.aimPosition;
        _usingManualMouse = defaultTarget == null;
        LockedTarget = defaultTarget;
        IsAiming = true;

        if (reticleVisual != null) reticleVisual.gameObject.SetActive(true);

        UpdateAim();
    }

    public void StopAiming()
    {
        IsAiming = false;
        LockedTarget = null;

        if (reticleVisual != null)
        {
            reticleVisual.gameObject.SetActive(false);
        }
    }

    private void UpdateAim()
    {
        Vector2 currentMouse = _inputHandler.aimPosition;

        // switch from autolock to manual when the mouse moves
        if (!_usingManualMouse && Vector2.Distance(currentMouse, _mouseStartPos) > mouseMoveDeadzonePixels)
        {
            _usingManualMouse = true;
            LockedTarget = null;
        }

        Vector3 targetPoint;

        if (!_usingManualMouse && LockedTarget != null)
        {
            targetPoint = LockedTarget.position;
        } else
        {
            targetPoint = GetMouseWorldPoint(currentMouse);
        }

        // flatten to player's plane and clamp to max range
        Vector3 offset = targetPoint - transform.position;
        offset.y = 0f;
        if (offset.sqrMagnitude < 0.001f)
        {
            AimDirection = transform.forward;
            AimPoint = transform.position + AimDirection * 2f;
        } else
        {
            AimDirection = offset.normalized;
            float clampedDist = Mathf.Min(offset.magnitude, _maxRange);
            AimPoint = transform.position + AimDirection * clampedDist;
        }

        if (reticleVisual != null)
        {
            reticleVisual.position = new Vector3(AimPoint.x, transform.position.y + reticleYOffset, AimPoint.z);
        }
    }

    // --- HELPER FUNCTIONS ---
    private Vector3 GetMouseWorldPoint(Vector2 screenPos)
    {
        if (_mainCam == null) _mainCam = Camera.main;
        if (_mainCam == null) return transform.position + transform.forward * 2f;

        Ray ray = _mainCam.ScreenPointToRay(screenPos);
        Plane groundPlane = new Plane(Vector3.up, new Vector3(0f, transform.position.y, 0f));
        if (groundPlane.Raycast(ray, out float enter))
        {
            return ray.GetPoint(enter);
        }
        
        return transform.position + transform.forward * 2f;
    }
}
