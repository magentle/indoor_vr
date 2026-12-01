using UnityEngine;

/// <summary>Render a shared light flag locally without per-frame network traffic.</summary>
public sealed class FurnitureLamp : MonoBehaviour
{
    private VRInteractable furniture;
    private Light source;
    private void Awake() { furniture = GetComponent<VRInteractable>(); }
    private void LateUpdate()
    {
        bool lit = furniture != null && furniture.Properties.lightEnabled;
        if (lit && source == null)
        {
            var child = new GameObject("Furniture light", typeof(Light));
            child.transform.SetParent(transform, false);
            var size = ObjLoaderManager.GetLocalRendererSize(gameObject);
            child.transform.localPosition = new Vector3(0, Mathf.Max(.05f,size.y*.75f),0);
            source = child.GetComponent<Light>();
            source.type = LightType.Spot;
            source.spotAngle = 80f;
            source.innerSpotAngle = 50f;
            source.color = new Color(1f,.90f,.74f);
            source.intensity = 2f; source.range = 5f;
            source.shadows = LightShadows.None;
        }
        if (source != null)
        {
            source.enabled = lit;
            source.transform.rotation = Quaternion.LookRotation(Vector3.down, Vector3.forward);
        }
    }
}
