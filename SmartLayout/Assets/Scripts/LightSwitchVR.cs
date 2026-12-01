using UnityEngine;
using UnityEngine.XR.Interaction.Toolkit;
using UnityEngine.XR.Interaction.Toolkit.Interactables;
using UnityEngine.XR.Interaction.Toolkit.Interactors;

public class LightSwitchVR : MonoBehaviour
{
    [Header("Target Object (包含所有灯光和灯泡材质)")]
    [SerializeField] private GameObject targetObject;

    [Header("Switch Settings")]
    [SerializeField] private bool isOn = false;

    [Header("Audio")]
    [SerializeField] private AudioSource clickAudio;

    private class EmissionData
    {
        public Material mat;
    }
    private EmissionData[] emissionDatas;

    private XRSimpleInteractable interactable;

    private void Awake()
    {
        interactable = GetComponent<XRSimpleInteractable>();
        if (interactable == null)
        {
            interactable = gameObject.AddComponent<XRSimpleInteractable>();
        }
    }

    private void Start()
    {
        interactable.selectEntered.AddListener(OnSelectEnter);
        RecordEmissionState();
        UpdateLightState();
    }

    private void RecordEmissionState()
    {
        if (targetObject == null) return;

        Renderer[] renderers = targetObject.GetComponentsInChildren<Renderer>();
        var emissionList = new System.Collections.Generic.List<EmissionData>();

        for (int i = 0; i < renderers.Length; i++)
        {
            Material mat = renderers[i].material;
            // 只记录有自发光配置的材质
            if (!mat.IsKeywordEnabled("_EMISSION")) continue;

            emissionList.Add(new EmissionData { mat = mat });
        }

        emissionDatas = emissionList.ToArray();
    }

    private void OnSelectEnter(SelectEnterEventArgs args)
    {
        ToggleLight();
    }

    public void ToggleLight()
    {
        isOn = !isOn;
        UpdateLightState();
        PlayClickSound();
    }

    public void SetLightState(bool state)
    {
        if (isOn != state)
        {
            isOn = state;
            UpdateLightState();
            PlayClickSound();
        }
    }

    private void UpdateLightState()
    {
        if (targetObject != null)
        {
            Light[] allLights = targetObject.GetComponentsInChildren<Light>();
            foreach (var light in allLights)
            {
                light.enabled = isOn;
            }
        }
        UpdateEmission();
    }

    private void UpdateEmission()
    {
        if (emissionDatas == null) return;

        foreach (var data in emissionDatas)
        {
            if (isOn)
            {
                data.mat.EnableKeyword("_EMISSION");
            }
            else
            {
                data.mat.DisableKeyword("_EMISSION");
            }
        }
    }

    private void PlayClickSound()
    {
        if (clickAudio != null)
        {
            clickAudio.Play();
        }
    }

    public void ManualToggle()
    {
        ToggleLight();
    }
}