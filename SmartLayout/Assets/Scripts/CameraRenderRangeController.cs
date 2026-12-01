using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.Rendering.Universal; // 引入 URP 命名空间
using System.Collections.Generic;

public class CameraRenderRangeController : MonoBehaviour
{
    [Header("Input Settings")]
    [Tooltip("The action to toggle the render range. Defaults to Left Hand Primary Button (X).")]
    [SerializeField]
    InputActionProperty m_ToggleAction;

    [Header("Camera Settings")]
    [Tooltip("The radius of the render range for objects.")]
    [SerializeField]
    float m_RenderRadius = 1.0f;

    [Tooltip("Layers that should be clipped at the render radius (e.g. Default, Props).")]
    [SerializeField]
    LayerMask m_ClippedLayers = 1; // Default layer

    [Tooltip("Layers that should remain visible at distance (e.g. Floor, Skybox).")]
    [SerializeField]
    LayerMask m_BackgroundLayers = 0; // Nothing by default, user must set this

    [Tooltip("Layers to exclude from the detail camera (e.g. EditorOnly, UI).")]
    [SerializeField]
    LayerMask m_ExcludedLayers = 0;

    Camera m_MainCamera;
    Camera m_DetailCamera; // The overlay camera for clipped objects
    GameObject m_MaskSphere; // The sphere used for depth masking
    UniversalAdditionalCameraData m_MainCameraData;
    
    float m_OriginalFarClip;
    int m_OriginalCullingMask;
    bool m_IsShortRange = false;

    void Awake()
    {
        Debug.Log("[CameraRenderRangeController] Awake called.");
        m_MainCamera = GetComponent<Camera>();
        if (m_MainCamera == null)
        {
            m_MainCamera = Camera.main;
        }
        
        if (m_MainCamera != null)
        {
            m_OriginalFarClip = m_MainCamera.farClipPlane;
            m_OriginalCullingMask = m_MainCamera.cullingMask;
            
            // Get URP data
            m_MainCameraData = m_MainCamera.GetComponent<UniversalAdditionalCameraData>();
            if (m_MainCameraData == null)
            {
                Debug.LogError("[CameraRenderRangeController] URP Camera Data not found! Ensure you are using URP.");
                enabled = false;
                return;
            }

            // Auto-exclude the EditorOnly layer if present
            int editorOnly = LayerMask.NameToLayer("EditorOnly");
            if (editorOnly >= 0)
                m_ExcludedLayers |= (1 << editorOnly);

            // Auto-exclude some common non-game layers to avoid rendering gizmos, UI, etc.
            string[] commonExcludeNames = new string[] { "UI", "Ignore Raycast", "TransparentFX", "Water" };
            foreach (var name in commonExcludeNames)
            {
                int li = LayerMask.NameToLayer(name);
                if (li >= 0)
                    m_ExcludedLayers |= (1 << li);
            }
        }
        else
        {
            Debug.LogError("[CameraRenderRangeController] CRITICAL: No camera found!");
            enabled = false;
            return;
        }

        SetupInputAction();
    }

    void SetupInputAction()
    {
        if (m_ToggleAction.reference == null)
        {
            if (m_ToggleAction.action == null || m_ToggleAction.action.bindings.Count == 0)
            {
                var action = new InputAction("Toggle Render Range", type: InputActionType.Button);
                action.AddBinding("<XRController>{LeftHand}/{PrimaryButton}");
                action.AddBinding("<OculusTouchController>{LeftHand}/primaryButton");
                action.AddBinding("<Keyboard>/x");
                m_ToggleAction = new InputActionProperty(action);
            }
        }
    }

    void OnEnable()
    {
        if (m_ToggleAction.action != null)
        {
            m_ToggleAction.action.Enable();
            m_ToggleAction.action.performed += OnTogglePerformed;
        }
    }

    void OnDisable()
    {
        if (m_ToggleAction.action != null)
        {
            m_ToggleAction.action.performed -= OnTogglePerformed;
            m_ToggleAction.action.Disable();
        }
        
        // Cleanup
        CleanupDualCameraSetup();
    }

    void Update()
    {
        if (m_IsShortRange && m_MaskSphere != null)
        {
            // Keep the mask sphere scale updated in case radius changes at runtime
            float diameter = m_RenderRadius * 2.0f;
            if (Mathf.Abs(m_MaskSphere.transform.localScale.x - diameter) > 0.001f)
            {
                m_MaskSphere.transform.localScale = Vector3.one * diameter;
            }
        }
    }

    void OnTogglePerformed(InputAction.CallbackContext context)
    {
        ToggleRenderRange();
    }

    [ContextMenu("Toggle Render Range")]
    public void ToggleRenderRange()
    {
        if (m_MainCamera == null) return;

        m_IsShortRange = !m_IsShortRange;
        
        if (m_IsShortRange)
        {
            SetupDualCamera();
            Debug.Log($"[CameraRenderRangeController] Switched to Dual Camera Mode.");
        }
        else
        {
            CleanupDualCameraSetup();
            Debug.Log($"[CameraRenderRangeController] Switched to Normal Mode.");
        }
    }

    void SetupDualCamera()
    {
        // 1. Configure Main Camera as Background Camera (Base)
        // It renders ONLY the background layers (Floor, Skybox)
        // And keeps a long FarClip
        // IMPORTANT: Intersect with original mask to ensure we don't show layers that were originally hidden (like UI, Hidden, etc.)
        // Ensure the main camera does NOT render clipped layers (e.g. floor) even if user included them
        int mainMask = (m_BackgroundLayers & m_OriginalCullingMask) & (~(int)m_ClippedLayers);
        m_MainCamera.cullingMask = mainMask;
        m_MainCamera.farClipPlane = Mathf.Max(m_OriginalFarClip, 1000f); // Ensure background is visible
        // Use skybox clear so background (sky) is drawn by the main camera
        m_MainCamera.clearFlags = CameraClearFlags.Skybox;

        // 2. Create Detail Camera (Overlay)
        if (m_DetailCamera == null)
        {
            GameObject camObj = new GameObject("DetailRenderCamera");
            camObj.transform.SetParent(m_MainCamera.transform);
            camObj.transform.localPosition = Vector3.zero;
            camObj.transform.localRotation = Quaternion.identity;
            camObj.transform.localScale = Vector3.one;

            m_DetailCamera = camObj.AddComponent<Camera>();
            var detailData = camObj.AddComponent<UniversalAdditionalCameraData>();
            
            // Copy basic settings
            m_DetailCamera.fieldOfView = m_MainCamera.fieldOfView;
            m_DetailCamera.nearClipPlane = m_MainCamera.nearClipPlane;
            m_DetailCamera.stereoTargetEye = StereoTargetEyeMask.Both; // Important for VR
            
            // Set as Overlay
            detailData.renderType = CameraRenderType.Overlay;
            m_DetailCamera.clearFlags = CameraClearFlags.Depth; // Don't clear color (background)

            // Hide the helper camera object from hierarchy and prevent it from being saved.
            // This reduces the chance editor gizmos / icons becoming visible or selectable.
            camObj.hideFlags = HideFlags.HideAndDontSave;
        }

        m_DetailCamera.gameObject.SetActive(true);
        
        // Configure Detail Camera to render ONLY clipped layers
        // IMPORTANT: Intersect with original mask to ensure we don't show layers that were originally hidden
        // Also remove any explicitly excluded layers (editor gizmos, UI, etc.)
        int detailMask = (m_ClippedLayers & m_OriginalCullingMask) & (~(int)m_ExcludedLayers);
        m_DetailCamera.cullingMask = detailMask;

        // Use a large far clip plane so we don't get planar clipping.
        // The spherical clipping is handled by the Depth Mask Sphere.
        m_DetailCamera.farClipPlane = Mathf.Max(m_OriginalFarClip, 1000f);
        m_DetailCamera.layerCullDistances = new float[32]; // Reset to default

        // Create Depth Mask Sphere
        if (m_MaskSphere == null)
        {
            m_MaskSphere = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            m_MaskSphere.name = "DepthMaskSphere";
            m_MaskSphere.transform.SetParent(m_DetailCamera.transform);
            m_MaskSphere.transform.localPosition = Vector3.zero;
            m_MaskSphere.transform.localRotation = Quaternion.identity;
            
            // Remove collider
            Destroy(m_MaskSphere.GetComponent<Collider>());
            
            // Set Material
            var renderer = m_MaskSphere.GetComponent<MeshRenderer>();
            Shader maskShader = Shader.Find("Custom/DepthMask");
            if (maskShader != null)
            {
                renderer.material = new Material(maskShader);
            }
            else
            {
                Debug.LogError("[CameraRenderRangeController] Custom/DepthMask shader not found! Spherical clipping will not work.");
            }
            
            // Set Layer to one of the clipped layers so it is rendered by the Detail Camera.
            // We pick the first bit set in detailMask.
            int maskLayer = 0;
            for(int i=0; i<32; i++)
            {
                if ((detailMask & (1<<i)) != 0)
                {
                    maskLayer = i;
                    break;
                }
            }
            m_MaskSphere.layer = maskLayer;
            
            // Ensure it doesn't cast shadows
            renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            renderer.receiveShadows = false;
        }
        
        m_MaskSphere.SetActive(true);
        m_MaskSphere.transform.localScale = Vector3.one * (m_RenderRadius * 2.0f);

        // Add to Stack
        if (m_MainCameraData != null)
        {
            m_MainCameraData.cameraStack.Clear();
            m_MainCameraData.cameraStack.Add(m_DetailCamera);
        }
    }

    void CleanupDualCameraSetup()
    {
        // Restore Main Camera
        if (m_MainCamera != null)
        {
            m_MainCamera.cullingMask = m_OriginalCullingMask;
            m_MainCamera.farClipPlane = m_OriginalFarClip;
            
            if (m_MainCameraData != null)
            {
                m_MainCameraData.cameraStack.Clear();
            }
        }

        // Disable Detail Camera
        if (m_DetailCamera != null)
        {
            m_DetailCamera.gameObject.SetActive(false);
            // We don't destroy it to save allocation next time, 
            // but in a real project you might want to manage lifecycle better.
        }

        if (m_MaskSphere != null)
        {
            m_MaskSphere.SetActive(false);
        }
    }
}
