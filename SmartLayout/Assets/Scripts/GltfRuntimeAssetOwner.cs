using GLTFast;
using UnityEngine;

/// <summary>Keep glTF meshes/materials alive with the spawned room or furniture.</summary>
public sealed class GltfRuntimeAssetOwner : MonoBehaviour
{
    private GltfImport import;

    public void Take(GltfImport value)
    {
        if (import != null) import.Dispose();
        import = value;
    }

    private void OnDestroy()
    {
        import?.Dispose();
        import = null;
    }
}
