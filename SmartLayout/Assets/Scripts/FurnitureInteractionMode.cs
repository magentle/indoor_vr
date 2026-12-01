using UnityEngine;

public static class FurnitureInteractionMode
{
    public static bool Simple => PlayerPrefs.GetInt("FurnitureSimpleControls", 1) != 0;
    public static bool Toggle()
    {
        foreach (var item in Object.FindObjectsOfType<VRInteractable>())
            if (item.HasActiveOperation) return false;
        PlayerPrefs.SetInt("FurnitureSimpleControls", Simple ? 0 : 1);
        PlayerPrefs.Save();
        FurniturePropertyPanel.CloseCurrent();
        return true;
    }
}
