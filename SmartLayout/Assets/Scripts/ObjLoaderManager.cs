using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using RoomDTO.ObjReader;
using UnityEngine;
using UnityEngine.Networking;
using Cysharp.Threading.Tasks;
using EasyButtons;
using GLTFast;
using RoomDTO;

#if UNITY_EDITOR
using UnityEditor;
#endif

public class ObjLoaderManager : MonoBehaviour
{
    public static ObjLoaderManager Singleton;

    /// <summary>`prefab_name` prefix marking a prop baked into a demo room shell.</summary>
    public const string DemoPrefabPrefix = "demopart:";

    public GameObject ObjStore;
    private GameObject activeRoomRoot;
    private Bounds activeRoomBounds;

    // Scene root of the loaded room shell (glTF main scene) and how many
    // children it had before the generated floor/wall parts were appended.
    // Demo props are resolved as child-index paths from exactly here.
    private Transform pendingSceneRoot;
    private Transform activeSceneRoot;
    private int activeSceneRootCount;
    private string activeRoomModelId;

    public bool HasActiveRoomBounds => activeRoomRoot != null && activeRoomBounds.size.x > 0f;
    public Bounds ActiveRoomBounds => activeRoomBounds;

    private void Awake()
    {
        Singleton = this;
    }


    public void LoadObjTest()
    {
        var name = "raw_model.obj";
        var path = "Assets/Scripts/model/";
        ObjMesh objInstace = new ObjMesh();

        objInstace = objInstace.LoadFromObj(path + name);
        if (objInstace == null) Debug.LogError("load model err");

        var idx = 0;
        foreach (var part in objInstace.listObjParts)
        {
            Mesh mesh = new Mesh();
            mesh.vertices = part.listVertex.ToArray(); //顶点

            mesh.triangles = ResetTriangles(part.listTriangle.ToArray()); //修改三角形面 翻转三角形面

            if (part.listUV.Count > 0)
            {
                mesh.uv = part.listUV.ToArray();
            }

            if (part.listNormal.Count > 0)
            {
                mesh.normals = part.listNormal.ToArray();
            }

            mesh.tangents = part.listTangent.ToArray();
            
            // 检查顶点数是否超过UInt16上限，如果超过则使用UInt32索引格式
            if (mesh.vertexCount > 65535)
            {
                mesh.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
                Debug.Log($"[ObjLoaderManager] Mesh顶点数超过65535，使用UInt32索引格式: {part.strMatName}");
            }
            
            mesh.RecalculateBounds();

            GameObject go = new GameObject(part.strMatName);
            // ==go.AddComponent<ObjDestroy>();

            MeshFilter meshFilter = go.AddComponent<MeshFilter>();
            meshFilter.mesh = mesh;
            go.AddComponent<MeshRenderer>();
            go.GetComponent<MeshRenderer>().material = new Material(Shader.Find("Universal Render Pipeline/Lit"));


            var textureName = objInstace.listObjMats[idx].map_Kd;

            // StartCoroutine(LoadTextureFromFile(go, path + textureName));
            idx++;
            //parts里面存储的有材质名称 根据材质名称生成材质球
            // MeshRenderer render = go.AddComponent<MeshRenderer>();
        }
    }

    public async UniTask LoadModelRemote(string endpoint, string id, Vector3 position, Quaternion rotation,
        Vector3 scale, LayoutProgress layoutProgress = null, string objectId = null,
        bool networkSpawned = false, bool readOnly = false)
    {
        var sourceNetwork=NetworkManager.Instance;
        int generation=sourceNetwork.ConnectionGeneration;
        bool Stale() => this==null || ObjStore==null || (!readOnly && sourceNetwork.ConnectionGeneration!=generation);
        string instanceId = string.IsNullOrEmpty(objectId)
            ? Guid.NewGuid().ToString()
            : objectId;
        // Bundled VR examples retain the source Unity meshes/materials and all
        // six envelope surfaces. Web-only dollhouse culling never runs here.
        if (readOnly && id.StartsWith("demo-", StringComparison.OrdinalIgnoreCase))
        {
            var request = Resources.LoadAsync<GameObject>("CompleteRooms/" + id.Substring(5));
            await request;
            if (Stale()) return;
            if (request.asset is GameObject prefab)
            {
                if (ObjStore.transform.Find(instanceId) != null) return;
                // Mirror the GLB path's hierarchy: glTFast parents the scene's
                // root nodes under its own SceneTransform, and locator paths
                // index their first step from there. The prefab's root plays
                // the scene-root role, so it must sit one level below a holder
                // for the same child-index paths to resolve.
                GameObject holder = new GameObject(instanceId);
                holder.transform.SetParent(ObjStore.transform, false);
                holder.transform.SetPositionAndRotation(position, rotation);
                holder.transform.localScale = scale;
                holder.tag = "Readonly";
                var room = Instantiate(prefab, holder.transform);
                foreach (Transform node in room.GetComponentsInChildren<Transform>(true))
                    node.gameObject.tag = "Readonly";
                pendingSceneRoot = holder.transform;
                PrepareRoomModel(holder, id);
                layoutProgress?.UpdateProgress();
                return;
            }
        }
        // 下载模型二进制数据
        byte[] modelData;
        try
        {
            Debug.Log($"[ObjLoaderManager] 开始下载模型: ID={id}, 端点={endpoint}");
            modelData = await DownloadModelBinary(endpoint, id, "model");
            Debug.Log($"[ObjLoaderManager] 下载完成: ID={id}, 数据大小={modelData.Length} bytes");
        }
        catch (Exception e)
        {
            Debug.LogError($"[ObjLoaderManager] 下载失败: ID={id}, 错误={e.Message}");
            throw;
        }

        // 检查是否已存在相同ID的模型
        if(Stale())return;
        if (ObjStore != null && ObjStore.transform.Find(instanceId) != null)
        {
            Debug.Log($"[ObjLoaderManager] 模型已存在: ID={id}, 跳过创建");
            return;
        }

        // 创建父对象
        GameObject parent = new GameObject(instanceId);
        Debug.Log($"[ObjLoaderManager] 创建模型对象: ID={id}");

        if (ObjStore == null)
        {
            Debug.LogError("[ObjLoaderManager] ObjStore 未设置");
            return;
        }
        
        parent.transform.parent = ObjStore.transform;
        parent.transform.position = readOnly ? position : new Vector3(position.x, 0f, position.z);
        parent.transform.rotation = readOnly
            ? rotation
            : Quaternion.Euler(0f, rotation.eulerAngles.y, 0f);
        parent.transform.localScale = readOnly ? scale : Vector3.one;
        if (readOnly) parent.tag = "Readonly";
        Rigidbody rigidbody = parent.AddComponent<Rigidbody>();
        rigidbody.isKinematic = true;
        rigidbody.useGravity = false;

        // 检测 GLB 魔数 (glTF)
        bool isGlb = modelData.Length >= 4
            && modelData[0] == 0x67 && modelData[1] == 0x6C
            && modelData[2] == 0x54 && modelData[3] == 0x46;

        if (isGlb)
        {
            Debug.Log($"[ObjLoaderManager] 检测到GLB格式，使用glTFast加载: ID={id}");
            bool loaded = await LoadGlbModel(modelData, parent, id, endpoint);
            if(Stale() || parent==null){if(parent!=null)Destroy(parent);return;}
            if (!loaded)
            {
                Destroy(parent);
                throw new InvalidOperationException($"GLB加载失败: ID={id}，请查看模型解析日志");
            }
            await LoadCollisionFromServer(endpoint, id, parent);
        }
        else
        {
            Debug.Log($"[ObjLoaderManager] 使用OBJ回退路径: ID={id}");
            string modelString = System.Text.Encoding.UTF8.GetString(modelData);
            string mtlString = "";
            try
            {
                var mtlData = await DownloadModelBinary(endpoint, id, "mtl");
                mtlString = System.Text.Encoding.UTF8.GetString(mtlData);
            }
            catch { /* MTL optional */ }
            if(Stale() || parent==null){if(parent!=null)Destroy(parent);return;}

            ObjMesh objInstace = new ObjMesh();
            objInstace = objInstace.LoadFromObj(modelString, mtlString);
            if (objInstace == null)
            {
                Debug.LogError($"[ObjLoaderManager] 加载模型失败: ID={id}");
                return;
            }
            Debug.Log($"[ObjLoaderManager] OBJ模型加载成功: ID={id}, 部件数={objInstace.listObjParts.Count}");

            var idx = 0;
            List<UniTask> waitList = new List<UniTask>();

            foreach (var part in objInstace.listObjParts)
            {
                Mesh mesh = new Mesh();
                mesh.vertices = part.listVertex.ToArray();
                mesh.triangles = ResetTriangles(part.listTriangle.ToArray());

                if (part.listUV.Count > 0)
                    mesh.uv = part.listUV.ToArray();

                if (part.listNormal.Count > 0)
                    mesh.normals = part.listNormal.ToArray();

                mesh.tangents = part.listTangent.ToArray();

                if (mesh.vertexCount > 65535)
                {
                    mesh.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
                    Debug.Log($"[ObjLoaderManager] Mesh顶点数超过65535，使用UInt32索引格式: {part.strMatName}");
                }

                mesh.RecalculateBounds();

                GameObject subObject = new GameObject(part.strMatName);
                subObject.transform.parent = parent.transform;
                subObject.transform.localPosition = Vector3.zero;
                subObject.transform.localRotation = Quaternion.identity;

                MeshFilter meshFilter = subObject.AddComponent<MeshFilter>();
                meshFilter.mesh = mesh;
                var meshRenderer = subObject.AddComponent<MeshRenderer>();
                meshRenderer.material = new Material(Shader.Find("Universal Render Pipeline/Lit"));
                meshRenderer.sharedMaterial.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;

                waitList.Add(LoadTextureFromFile(endpoint, subObject, id));
                idx++;
            }

            await UniTask.WhenAll(waitList);
            if(Stale() || parent==null){if(parent!=null)Destroy(parent);return;}

            Debug.Log($"[ObjLoaderManager] 准备创建MeshCollider, parent={parent.name}, 子物体数量={parent.transform.childCount}");
            CreateMeshCollider(parent);
            Debug.Log($"[ObjLoaderManager] CreateMeshCollider完成");
        }

        if(Stale() || parent==null){if(parent!=null)Destroy(parent);return;}
        if (readOnly)
            PrepareRoomModel(parent, id);
        else
            NormalizeFurnitureModel(parent);

        // 添加Box Collider Gizmo组件
        if (parent.GetComponent<BoxColliderGizmo>() == null)
        {
            var selectGizmo = parent.AddComponent<BoxColliderGizmo>();
            selectGizmo.enabled = false;
        }
        
        // 添加VRInteractable组件
        if (!readOnly && parent.GetComponent<VRInteractable>() == null)
        {
            var interactable = parent.AddComponent<VRInteractable>();
            interactable.Initialize(instanceId, id, parent.transform.position,
                parent.transform.rotation, Vector3.one, networkSpawned);
        }

        // 注册到网络
        if (!readOnly)
        {
            if (networkSpawned)
                NetworkManager.Instance.TrackNetworkModel(parent, instanceId, id);
            else
                NetworkManager.Instance.RegisterModel(parent, id, instanceId);
        }

        if (layoutProgress != null)
        {
            layoutProgress.UpdateProgress();
        }

#if UNITY_EDITOR && !UNITY_WEBGL
        // Asset export is an editor authoring operation, not part of room joining.
        // glTF runtime textures may be GPU-only; exporting also mutates live materials.
        if (!Application.isPlaying) SaveModel(id, parent);
#endif
    }

    public void ResetScene()
    {
        foreach (Transform child in ObjStore.transform)
        {
            if (child.gameObject.tag == "Readonly") continue;

            Destroy(child.gameObject);
        }
    }

#if UNITY_EDITOR
    public void SaveModel(string id, GameObject targetGameObject)
    {
        int idx = 0;
        string prefabPath = $"Assets/ExportFBX/Cached/{id}";
        if (!Directory.Exists(prefabPath))
        {
            Directory.CreateDirectory(prefabPath);
            Directory.CreateDirectory(Path.Combine(prefabPath, "Materials"));
            Directory.CreateDirectory(Path.Combine(prefabPath, "Meshs"));
            Directory.CreateDirectory(Path.Combine(prefabPath, "Textures"));

            AssetDatabase.Refresh();

            idx = 0;
            foreach (Material mat in targetGameObject.GetComponentsInChildren<Renderer>().Select(r => r.sharedMaterial)
                         .ToArray())
            {
                // 先保存材质
                Texture2D texture2D = mat.mainTexture as Texture2D;
                byte[] dataBytes = texture2D.EncodeToPNG();
                string saveTexturePath = $"{prefabPath}/Textures" + $"/texture_{idx}.png";
                FileStream fileStream = File.Open(saveTexturePath, FileMode.OpenOrCreate);
                fileStream.Write(dataBytes, 0, dataBytes.Length);
                fileStream.Close();
                AssetDatabase.SaveAssets();
                AssetDatabase.Refresh();

                Destroy(mat.mainTexture);

                mat.mainTexture = AssetDatabase.LoadAssetAtPath<Texture2D>(saveTexturePath);

                AssetDatabase.CreateAsset(mat, $"{prefabPath}/Materials/{mat.name.Split("/")[1]}_{idx}.mat");
                // Debug.Log(AssetDatabase.GetAssetPath(mat));
                idx++;
            }

            idx = 0;
            foreach (var meshFilter in targetGameObject.GetComponentsInChildren<MeshFilter>().ToArray())
            {
                Debug.Log(idx);
                var meshToSave = GameObject.Instantiate(meshFilter.mesh) as Mesh;
                MeshUtility.Optimize(meshToSave);

                var savePath = $"{prefabPath}/Meshs/{meshFilter.name}_{idx}.asset";
                AssetDatabase.CreateAsset(meshToSave, savePath);

                Destroy(meshFilter.mesh);
                meshFilter.mesh = AssetDatabase.LoadAssetAtPath<Mesh>(savePath);
                idx++;
            }


            GameObject savedPrefab = PrefabUtility.SaveAsPrefabAssetAndConnect(
                targetGameObject,
                Path.Combine($"{prefabPath}/model.prefab"),
                InteractionMode.UserAction
            );
        }
    }
#endif


    public async UniTask LoadTextureFromFile(string endpoint, GameObject obj, string id)
    {
        endpoint += "/load_texture/" + id;


        // 使用 UnityWebRequest 加载本地文件
        using (UnityWebRequest www =
               UnityWebRequestTexture.GetTexture(endpoint))
        {
            await www.SendWebRequest();

            if (www.result != UnityWebRequest.Result.Success)
            {
                Debug.LogError(www.error);
            }
            else
            {
                string cachePath = Application.temporaryCachePath + "/" + id + ".png";
                // FileStream fs = new FileStream(cachePath, FileMode.OpenOrCreate);
                // var textureBytes = www.downloadHandler.data;
                // fs.Write(textureBytes, 0, textureBytes.Length);
                // fs.Close();
                //
                // FileStream fsRead = new FileStream(cachePath, FileMode.Open);
                // byte[] buffer = new byte[fs.Length];
                // fsRead.Read(buffer, 0, buffer.Length);
                //
                // // 获取纹理并应用到材质
                // var texture = new Texture2D(1024, 1024, TextureFormat.ARGB4444, false);
                // texture.LoadImage(buffer);                
                // fsRead.Close();
                Texture texture = DownloadHandlerTexture.GetContent(www);
                if(obj!=null)obj.GetComponent<MeshRenderer>().material.mainTexture = texture;
            }
        }
    }

    async UniTask<string> DownloadFile(string endpoint, string id, string fileType)
    {
        Debug.Log($"加载模型{id} {fileType}");
        endpoint += "/load_model";
        string jsonData = $"{{\n    \"id\": \"{id}\",\n    \"type\": \"{fileType}\"\n}}";

        UnityWebRequest request = UnityWebRequest.Post(endpoint, jsonData, "application/json");
        await request.SendWebRequest();

        if (request.isDone && request.result == UnityWebRequest.Result.Success)
        {
            return request.downloadHandler.text;
        }

        Debug.LogError($"[ObjLoaderManager] 下载文件失败: ID={id}, 类型={fileType}, 错误={request.error}, 状态码={request.responseCode}");
        throw new InvalidOperationException($"Asset not found: {request.error}");
    }

    async UniTask<byte[]> DownloadModelBinary(string endpoint, string id, string fileType)
    {
        Debug.Log($"[ObjLoaderManager] 下载二进制: ID={id}, 类型={fileType}");
        endpoint += "/load_model";
        string jsonData = $"{{\n    \"id\": \"{id}\",\n    \"type\": \"{fileType}\"\n}}";

        UnityWebRequest request = UnityWebRequest.Post(endpoint, jsonData, "application/json");
        request.timeout = 120;
        await request.SendWebRequest();

        if (request.result == UnityWebRequest.Result.Success)
        {
            Debug.Log($"[ObjLoaderManager] 二进制下载成功: ID={id}, 类型={fileType}, 大小={request.downloadHandler.data.Length} bytes");
            return request.downloadHandler.data;
        }

        Debug.LogError($"[ObjLoaderManager] 二进制下载失败: ID={id}, 类型={fileType}, 错误={request.error}");
        throw new InvalidOperationException($"Asset not found: {request.error}");
    }

    async UniTask<bool> LoadGlbModel(byte[] data, GameObject parent, string modelId, string serverUrl)
    {
        var gltf = new GltfImport(logger: new GLTFast.Logging.ConsoleLogger());

        var settings = new ImportSettings
        {
            GenerateMipMaps = true,
            AnisotropicFilterLevel = 1,
            NodeNameMethod = NameImportMethod.OriginalUnique
        };

        // Use LoadGltfBinary with explicit URI for resolving relative paths
        try
        {
            bool success = await gltf.LoadGltfBinary(data, new Uri(serverUrl), settings);
            if(this==null || parent==null)return false;
            if (!success)
            {
                Debug.LogError($"[ObjLoaderManager] glTFast.Load 失败: ID={modelId}");
                return false;
            }

            // Preserve glTF node order for shared demo-furniture paths.
            var instantiator = new GameObjectInstantiator(gltf, parent.transform);
            success = await gltf.InstantiateMainSceneAsync(instantiator);
            if(this==null || parent==null)return false;
            if (!success)
            {
                Debug.LogError($"[ObjLoaderManager] glTFast.InstantiateMainSceneAsync 失败: ID={modelId}");
                return false;
            }
            pendingSceneRoot = instantiator.SceneTransform;
            parent.AddComponent<GltfRuntimeAssetOwner>().Take(gltf);
            gltf = null; // Owner releases GPU resources when the model is removed.
            Debug.Log($"[ObjLoaderManager] GLB模型实例化完成: ID={modelId}, 子物体数量={parent.transform.childCount}");
            return true;
        }
        finally
        {
            gltf?.Dispose();
        }
    }

    async UniTask LoadCollisionFromServer(string endpoint, string id, GameObject target)
    {
        GltfImport gltf = null;
        try
        {
            byte[] colData = await DownloadModelBinary(endpoint, id, "collision");
            if(this==null || target==null)return;
            gltf = new GltfImport();
            bool success = await gltf.Load(colData);
            if(this==null || target==null)return;
            if (!success)
            {
                Debug.LogWarning($"[ObjLoaderManager] 碰撞GLB加载失败: ID={id}");
                return;
            }

            var tempGo = new GameObject("_temp_collision");
            success = await gltf.InstantiateMainSceneAsync(tempGo.transform);
            if(this==null || target==null){if(tempGo!=null)Destroy(tempGo);return;}
            if (!success)
            {
                UnityEngine.Object.Destroy(tempGo);
                Debug.LogWarning($"[ObjLoaderManager] 碰撞GLB实例化失败: ID={id}");
                return;
            }

            // V-HACD collision GLB contains multiple convex hull meshes.
            // Create a convex MeshCollider child for each hull.
            MeshFilter[] meshFilters = tempGo.GetComponentsInChildren<MeshFilter>();
            if (meshFilters.Length == 0)
            {
                UnityEngine.Object.Destroy(tempGo);
                Debug.LogWarning($"[ObjLoaderManager] 碰撞GLB无网格数据: ID={id}");
                return;
            }

            GameObject colliderContainer = new GameObject("Colliders");
            colliderContainer.transform.SetParent(target.transform);
            colliderContainer.transform.localPosition = Vector3.zero;
            colliderContainer.transform.localRotation = Quaternion.identity;

            int hullCount = 0;
            foreach (var mf in meshFilters)
            {
                if (mf.sharedMesh == null || mf.sharedMesh.vertexCount < 4)
                    continue;

                GameObject hullGo = new GameObject($"hull_{hullCount}");
                // Collision GLB is instantiated under a temporary origin. Copy
                // its transform relative to that origin, not its world pose;
                // otherwise furniture away from (0,0,0) gets colliders at the
                // room origin.
                hullGo.transform.SetParent(colliderContainer.transform, false);
                hullGo.transform.localPosition = tempGo.transform.InverseTransformPoint(mf.transform.position);
                hullGo.transform.localRotation = Quaternion.Inverse(tempGo.transform.rotation)
                    * mf.transform.rotation;
                hullGo.transform.localScale = mf.transform.lossyScale;

                MeshCollider mc = hullGo.AddComponent<MeshCollider>();
                mc.sharedMesh = mf.sharedMesh;
                mc.convex = true;  // V-HACD hulls are always convex

                hullCount++;
            }

            if (hullCount > 0)
            {
                colliderContainer.AddComponent<GltfRuntimeAssetOwner>().Take(gltf);
                gltf = null;
            }
            else Destroy(colliderContainer);
            UnityEngine.Object.Destroy(tempGo);
            Debug.Log($"[ObjLoaderManager] V-HACD碰撞体已设置: ID={id}, 凸包数={hullCount}");
        }
        catch (Exception e)
        {
            Debug.LogWarning($"[ObjLoaderManager] 碰撞网格下载失败（模型可能无碰撞数据）: ID={id}, 错误={e.Message}");
        }
        finally { gltf?.Dispose(); }
    }

    // Deprecated compatibility shell: remove after every bundled demo asset
    // includes complete walls and a floor. Room coordinates must not depend on it.
    private const float DemoRoomWallHeight = 2.8f;
    private const float DemoRoomWallThickness = 0.08f;
    // Invisible collision walls around every room shell so players cannot
    // walk/teleport out of rooms whose meshes carry no colliders (server
    // collision GLB missing or download failure must not let players fall).
    private const float AirWallThickness = 0.15f;
    private const float AirWallHeadroom = 3f;    // extra height above the shell
    private const float AirWallBaseDrop = 0.25f; // extend below the floor plane
    private static readonly Regex DemoLodName = new Regex(
        @"_LOD0*(\d+)$", RegexOptions.IgnoreCase | RegexOptions.Compiled);

    /// <summary>
    /// Raised when a room shell's scene root has been claimed, so baked-prop
    /// locators finally resolve. A snapshot can arrive before the shell is in
    /// memory; the handler re-materialises props that were skipped back then.
    /// </summary>
    public event Action DemoShellReady;

    private void PrepareRoomModel(GameObject parent, string modelId)
    {
        PrototypeRoomEnvironment.DisableLegacyRoomFill(parent);
        // Claim the shell's glTF scene root before the generated floor and
        // walls are appended to it, so a demo prop path can never resolve to a
        // part this code generated instead of a real node of the export.
        activeSceneRoot = pendingSceneRoot;
        activeSceneRootCount = activeSceneRoot != null ? activeSceneRoot.childCount : 0;
        activeRoomModelId = modelId;

        // glTFast 6 does not interpret MSFT_lod. Those exports contain LOD00
        // and LOD01 as ordinary overlapping children, which causes flicker.
        foreach (Transform node in parent.GetComponentsInChildren<Transform>(true))
        {
            Match match = DemoLodName.Match(node.name);
            if (match.Success && int.TryParse(match.Groups[1].Value, out int level) && level > 0)
                node.gameObject.SetActive(false);
        }

        if (!TryGetLocalRendererBounds(parent, out Bounds fullBounds)) return;

        var nodes = parent.GetComponentsInChildren<Transform>(true);
        var frameMin = nodes.FirstOrDefault(t => t.name == "__RoomFrameMin");
        var frameMax = nodes.FirstOrDefault(t => t.name == "__RoomFrameMax");
        bool completeSourceRoom = frameMin != null && frameMax != null;
        Bounds frameBounds = fullBounds;
        if (completeSourceRoom)
        {
            var a = parent.transform.InverseTransformPoint(frameMin.position);
            var b = parent.transform.InverseTransformPoint(frameMax.position);
            frameBounds.SetMinMax(Vector3.Min(a, b), Vector3.Max(a, b));
        }

        // Preset props need no origin correction: the manifest poses are measured
        // from this same frame (centre in x/z, floor in y), so the wire pose is
        // already the room-local pose both clients place props at.
        ApplyDemoShellHiding();
        if (!TryGetLocalRendererBounds(parent, out Bounds localBounds))
            localBounds = fullBounds;

        // All read-only room assets use the same bottom-centred frame as the
        // Planner, including direct-upload GLBs whose pivot is at mid-height.
        Vector3 localOffset = new Vector3(
            -frameBounds.center.x,
            -frameBounds.min.y,
            -frameBounds.center.z);
        foreach (Transform child in parent.transform) child.localPosition += localOffset;

        Renderer[] renderers = parent.GetComponentsInChildren<Renderer>(false);
        TryGetLocalRendererBounds(parent, out localBounds);

        bool hasFloor = false;
        bool hasWalls = false;
        foreach (Renderer renderer in renderers)
        {
            string lowerName = renderer.name.ToLowerInvariant();
            // Alpha-blended architectural glass must not cast an opaque slab
            // shadow across the entire room. Keep the source glTF PBR shader.
            if (modelId.StartsWith("demo-Hotel_") &&
                (lowerName.Contains("window_glass") || lowerName.Contains("shower_screen")))
                renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            if (lowerName.Contains("floor")) hasFloor = true;
            if (lowerName.Contains("wall")) hasWalls = true;
            if (!lowerName.Contains("wall") && !lowerName.Contains("ceiling") && !lowerName.Contains("floor")) continue;
            // Real wall meshes are sometimes exported with outward-facing
            // normals only. URP's _Cull=0 makes them visible from inside VR.
            Material[] materials = renderer.materials;
            foreach (Material material in materials)
            {
                if (material != null && material.HasProperty("_Cull")) material.SetFloat("_Cull", 0f);
                if (material != null) material.doubleSidedGI = true;
            }
            renderer.materials = materials;
        }

        bool isDemo = modelId.StartsWith("demo-", StringComparison.OrdinalIgnoreCase);
        float padding = isDemo && !hasFloor ? 1.2f : 0f;
        float width = completeSourceRoom ? frameBounds.size.x : Mathf.Max(localBounds.size.x + padding, isDemo ? 3.5f : 0.5f);
        float depth = completeSourceRoom ? frameBounds.size.z : Mathf.Max(localBounds.size.z + padding, isDemo ? 3.5f : 0.5f);
        Vector3 localCenter = Vector3.zero;

        if (isDemo && !hasFloor)
        {
            CreateDemoShellPart(parent.transform, "GeneratedFloor",
                localCenter + Vector3.down * (DemoRoomWallThickness * 0.5f),
                new Vector3(width, DemoRoomWallThickness, depth),
                new Color(0.65f, 0.61f, 0.55f));
        }

        if (isDemo && !hasWalls)
        {
            float wallY = localCenter.y + DemoRoomWallHeight * 0.5f;
            CreateDemoShellPart(parent.transform, "GeneratedBackWall",
                new Vector3(localCenter.x, wallY,
                    localCenter.z - depth * 0.5f + DemoRoomWallThickness * 0.5f),
                new Vector3(width, DemoRoomWallHeight, DemoRoomWallThickness),
                new Color(0.86f, 0.83f, 0.77f));
            CreateDemoShellPart(parent.transform, "GeneratedLeftWall",
                new Vector3(localCenter.x - width * 0.5f + DemoRoomWallThickness * 0.5f,
                    wallY, localCenter.z),
                new Vector3(DemoRoomWallThickness, DemoRoomWallHeight, depth),
                new Color(0.82f, 0.79f, 0.73f));
        }

        Debug.Log($"[ObjLoaderManager] 示例房间已归一化: ID={modelId}, " +
                  $"size={width:F2}x{DemoRoomWallHeight:F2}x{depth:F2}, " +
                  $"generatedFloor={!hasFloor}, generatedWalls={!hasWalls}");

        activeRoomRoot = parent;
        float roomHeight = completeSourceRoom ? frameBounds.size.y : Mathf.Max(localBounds.size.y, DemoRoomWallHeight);
        activeRoomBounds = new Bounds(
            new Vector3(parent.transform.position.x, roomHeight * 0.5f, parent.transform.position.z),
            new Vector3(width, roomHeight, depth));
        // A snapshot may precede room loading. Replay its baked props only
        // after the shell has been recentered and the visual offset is known.
        if (activeSceneRoot != null) DemoShellReady?.Invoke();
        // Native complete rooms already carry the original floor geometry.
        // A rectangular helper would fill stair openings and L-shaped cutouts.
        if (completeSourceRoom && parent.GetComponentsInChildren<MeshCollider>().Length > 0) return;
        GameObject placementFloor = new GameObject("RoomPlacementFloorCollider");
        placementFloor.tag = "Readonly";
        placementFloor.layer = parent.layer;
        placementFloor.transform.SetParent(parent.transform, false);
        var floorCollider = placementFloor.AddComponent<BoxCollider>();
        floorCollider.center = new Vector3(0f, -0.04f, 0f);
        floorCollider.size = new Vector3(width, 0.08f, depth);
        CreateRoomAirWalls(parent.transform, width, depth, roomHeight);
        Debug.Log($"[ObjLoaderManager] Room bounds ready: ID={modelId}, " +
                  $"size={width:F2}x{roomHeight:F2}x{depth:F2}, airWalls=4, " +
                  $"sceneRoot={(activeSceneRoot != null ? activeSceneRoot.name : "<none>")}," +
                  $"rootNodes={activeSceneRootCount}");
    }

    /// <summary>
    /// Builds four invisible BoxCollider walls flush with the room bounds.
    /// They stop the VR player even when the room mesh itself has no
    /// colliders (scanned GLBs, missing server collision data, demo shells).
    /// </summary>
    private void CreateRoomAirWalls(Transform parent, float width, float depth, float roomHeight)
    {
        GameObject walls = new GameObject("RoomAirWalls");
        walls.tag = "Readonly";
        walls.layer = parent.gameObject.layer;
        walls.transform.SetParent(parent, false);

        // From slightly below the floor to above the shell so neither the
        // CharacterController skin nor a high teleport arc can slip over.
        float wallHeight = roomHeight + AirWallHeadroom + AirWallBaseDrop;
        float wallCenterY = wallHeight * 0.5f - AirWallBaseDrop;
        float halfWidth = width * 0.5f;
        float halfDepth = depth * 0.5f;
        float offset = AirWallThickness * 0.5f;

        // Walls sit just OUTSIDE the bounds so the inner face is flush with
        // the room edge; furniture clamping keeps furniture inside anyway.
        AddAirWall(walls.transform, "AirWallEast",
            new Vector3(halfWidth + offset, wallCenterY, 0f),
            new Vector3(AirWallThickness, wallHeight, depth + AirWallThickness * 2f));
        AddAirWall(walls.transform, "AirWallWest",
            new Vector3(-(halfWidth + offset), wallCenterY, 0f),
            new Vector3(AirWallThickness, wallHeight, depth + AirWallThickness * 2f));
        AddAirWall(walls.transform, "AirWallNorth",
            new Vector3(0f, wallCenterY, halfDepth + offset),
            new Vector3(width + AirWallThickness * 2f, wallHeight, AirWallThickness));
        AddAirWall(walls.transform, "AirWallSouth",
            new Vector3(0f, wallCenterY, -(halfDepth + offset)),
            new Vector3(width + AirWallThickness * 2f, wallHeight, AirWallThickness));
    }

    private static void AddAirWall(Transform parent, string name, Vector3 localCenter, Vector3 size)
    {
        GameObject wall = new GameObject(name);
        wall.tag = "Readonly";
        wall.layer = parent.gameObject.layer;
        wall.transform.SetParent(parent, false);
        wall.transform.localPosition = localCenter;
        wall.transform.localRotation = Quaternion.identity;
        var collider = wall.AddComponent<BoxCollider>();
        collider.center = Vector3.zero;
        collider.size = size;
    }

    /// <summary>
    /// True for furniture that ships baked into a demo room shell. Callers must
    /// detach it from the shell instead of downloading a model: there is no
    /// `/load_model` asset behind a "demopart:" prefab.
    /// </summary>
    public static bool IsDemoPrefab(string prefab) => !string.IsNullOrEmpty(prefab)
        && prefab.StartsWith(DemoPrefabPrefix, StringComparison.OrdinalIgnoreCase);

    // ------------------------------------------------------------------
    // Baked demo props
    // ------------------------------------------------------------------

    /// <summary>Scene the current shell was published for, and which locators it
    /// owns the nodes of.</summary>
    private string demoShellScene;
    private readonly HashSet<string> demoShellLocators = new HashSet<string>();
    private readonly Dictionary<string, List<string>> demoShellParts =
        new Dictionary<string, List<string>>();

    /// <summary>
    /// Records the snapshot's baked-prop set and hides every one of those nodes.
    ///
    /// Hiding the *whole* set — not just the props that still have a row — is
    /// what makes a deletion stick: `vr_furniture` rows come and go while the
    /// shell GLB is immutable, so a prop somebody deleted has no row at all and
    /// would otherwise be drawn by the shell of every later join.
    ///
    /// The set is kept, not just applied once, because the snapshot can arrive
    /// before the room model has finished loading.
    /// </summary>
    public void PrepareDemoShell(string sceneId, List<string> locators,
        Dictionary<string, List<string>> parts)
    {
        demoShellScene = sceneId;
        demoShellLocators.Clear();
        demoShellParts.Clear();
        foreach (var locator in locators ?? new List<string>())
        {
            if (!string.IsNullOrEmpty(locator)) demoShellLocators.Add(locator);
        }
        if (parts != null)
        {
            foreach (var pair in parts)
            {
                if (pair.Value != null) demoShellParts[pair.Key] = pair.Value;
            }
        }
        ApplyDemoShellHiding();
    }

    /// <summary>
    /// Hides the recorded baked props against the room shell that is loaded now.
    /// Safe to call repeatedly: a node is only hidden once, and locators of
    /// another scene simply do not resolve.
    /// </summary>
    private void ApplyDemoShellHiding()
    {
        if (demoShellLocators.Count == 0) return;
        int hidden = 0;
        foreach (var locator in demoShellLocators)
        {
            if (!TryResolveDemoNode(locator, out Transform node)) continue;
            if (node.gameObject.activeSelf) hidden++;
            node.gameObject.SetActive(false);
        }
        if (hidden > 0)
        {
            Debug.Log($"[ObjLoaderManager] 示例房间烘焙家具已隐藏 {hidden} 个节点 " +
                      $"(scene={demoShellScene}, locators={demoShellLocators.Count})");
        }
    }

    /// <summary>
    /// Turns one baked prop into an ordinary editable furniture object, shaped
    /// exactly like a downloaded prefab: a root whose pivot is the visual
    /// bottom-centre, ready for the collider and interaction component the
    /// network layer attaches.
    ///
    /// The shell's own copy is deactivated rather than moved, so the shell
    /// stays complete and every later join can materialise the prop again from
    /// a pristine node.
    /// </summary>
    public bool TryMaterializeDemoFurniture(string prefab, string objectId,
        Vector3 position, Quaternion rotation, out GameObject model)
    {
        model = null;
        if (!TryResolveDemoNode(prefab, out Transform node))
        {
            // Not fatal: the prop is still drawn by the read-only shell, so the
            // room stays complete and the join must not be aborted.
            Debug.LogWarning($"[ObjLoaderManager] 示例家具未在外壳中定位到: id={objectId}, prefab={prefab}");
            return false;
        }
        if (ObjStore == null)
        {
            Debug.LogWarning($"[ObjLoaderManager] ObjStore 未设置，无法创建可编辑示例家具");
            return false;
        }

        GameObject root = new GameObject(objectId);
        root.transform.SetParent(ObjStore.transform, false);
        // Reconstruct the authored primary-node frame BEFORE applying the
        // current network pose. Parts must not move the pivot or double-rotate.
        var sourceRenderers = node.GetComponentsInChildren<Renderer>(true);
        if (sourceRenderers.Length == 0) { Destroy(root); return false; }
        Bounds sourceBounds = sourceRenderers[0].bounds;
        foreach (var renderer in sourceRenderers) sourceBounds.Encapsulate(renderer.bounds);
        root.transform.position = new Vector3(sourceBounds.center.x, sourceBounds.min.y, sourceBounds.center.z);
        Vector3 forward = node.forward;
        root.transform.rotation = Quaternion.Euler(0f, Mathf.Atan2(forward.x, forward.z) * Mathf.Rad2Deg, 0f);
        root.transform.localScale = Vector3.one;

        GameObject copy = Instantiate(node.gameObject);
        copy.name = node.name;
        copy.SetActive(true);
        copy.transform.SetParent(root.transform, true);
        AttachDemoParts(prefab, root.transform);
        node.gameObject.SetActive(false);

        // A single kinematic interaction root owns all geometry. Imported
        // colliders/rigidbodies must not turn paper sheets into physics actors.
        foreach (var child in root.GetComponentsInChildren<Transform>(true)) child.gameObject.isStatic = false;
        foreach (var collider in root.GetComponentsInChildren<Collider>(true))
        { collider.enabled = false; Destroy(collider); }
        foreach (var body in root.GetComponentsInChildren<Rigidbody>(true))
        { body.isKinematic = true; body.useGravity = false; Destroy(body); }
        // One simple collider per authored part gives selectable surfaces
        // without a giant empty box around an L-shaped desk group.
        foreach (Transform part in root.transform)
        {
            if (!TryGetLocalRendererBounds(part.gameObject, out Bounds partBounds)) continue;
            // Do not fill a desk's knee space with a solid AABB. The chair
            // must slide underneath the tabletop instead of hitting air.
            if (part.name == "Workdesk" || part.name == "Workdesk_extension")
            {
                float thickness = Mathf.Min(.045f, partBounds.size.y * .1f);
                AddFurnitureBox(part.gameObject,
                    new Vector3(partBounds.center.x, partBounds.max.y - thickness * .5f, partBounds.center.z),
                    new Vector3(partBounds.size.x, thickness, partBounds.size.z));
                float leg = Mathf.Min(.045f, Mathf.Min(partBounds.size.x, partBounds.size.z) * .1f);
                foreach (float x in new[] { partBounds.min.x + leg, partBounds.max.x - leg })
                    foreach (float z in new[] { partBounds.min.z + leg, partBounds.max.z - leg })
                        AddFurnitureBox(part.gameObject, new Vector3(x, partBounds.center.y, z),
                            new Vector3(leg, partBounds.size.y - thickness, leg));
                continue;
            }
            if (part.name.StartsWith("Chair_wooden", StringComparison.Ordinal))
            {
                float seatY = partBounds.min.y + partBounds.size.y * .46f;
                AddFurnitureBox(part.gameObject, new Vector3(partBounds.center.x, seatY, partBounds.center.z),
                    new Vector3(partBounds.size.x, .05f, partBounds.size.z));
                foreach (float x in new[] { partBounds.min.x + .035f, partBounds.max.x - .035f })
                    foreach (float z in new[] { partBounds.min.z + .035f, partBounds.max.z - .035f })
                        AddFurnitureBox(part.gameObject, new Vector3(x, (partBounds.min.y + seatY) * .5f, z),
                            new Vector3(.035f, seatY - partBounds.min.y, .035f));
                // Locate the back from its actual upper vertices, not an
                // assumed forward axis (imported chairs can face either way).
                bool hasBack = false;
                Bounds back = default;
                foreach (var filter in part.GetComponentsInChildren<MeshFilter>())
                {
                    if (filter.sharedMesh == null || !filter.sharedMesh.isReadable) continue;
                    foreach (var vertex in filter.sharedMesh.vertices)
                    {
                        Vector3 point = part.InverseTransformPoint(filter.transform.TransformPoint(vertex));
                        if (point.y < seatY + .06f) continue;
                        if (!hasBack) { back = new Bounds(point, Vector3.zero); hasBack = true; }
                        else back.Encapsulate(point);
                    }
                }
                if (hasBack) AddFurnitureBox(part.gameObject, back.center, Vector3.Max(back.size, Vector3.one * .015f));
                else AddFurnitureBox(part.gameObject, new Vector3(partBounds.center.x,
                    (seatY + partBounds.max.y) * .5f, partBounds.max.z - .025f),
                    new Vector3(partBounds.size.x, partBounds.max.y - seatY, .05f));
                continue;
            }
            var collider = part.gameObject.AddComponent<BoxCollider>();
            collider.center = partBounds.center;
            collider.size = partBounds.size;
        }
        if (root.GetComponentInChildren<Collider>(true) == null)
        {
            Debug.LogWarning($"[ObjLoaderManager] 示例家具无可碰撞几何，保持外壳原状: prefab={prefab}");
            Destroy(root);
            return false;
        }
        // The caller's pose is authoritative: re-apply it because the normaliser
        // grounds the pivot, which is right for placement but wrong for a prop
        // that belongs on a desk or a shelf.
        root.transform.position = position;
        root.transform.rotation = rotation;
        model = root;
        return true;
    }

    private static void AddFurnitureBox(GameObject part, Vector3 center, Vector3 size)
    {
        var collider = part.AddComponent<BoxCollider>();
        collider.center = center;
        collider.size = size;
    }

    /// <summary>
    /// Resolves "demopart:&lt;scene&gt;:&lt;child-index path&gt;" against the loaded
    /// shell. Indices follow the glTF children order, which glTFast reproduces.
    /// </summary>
    public bool TryResolveDemoNode(string prefab, out Transform node)
    {
        node = null;
        if (!IsDemoPrefab(prefab) || activeSceneRoot == null) return false;
        string tail = prefab.Substring(DemoPrefabPrefix.Length);
        int separator = tail.IndexOf(':');
        if (separator <= 0) return false;
        string scene = tail.Substring(0, separator);
        // Guards against resolving a prop against the wrong room's shell.
        if (activeRoomModelId != null && !SceneMatches(activeRoomModelId, scene)) return false;
        string path = tail.Substring(separator + 1);
        if (string.IsNullOrEmpty(path)) return false;

        Transform current = activeSceneRoot;
        bool top = true;
        foreach (string step in path.Split('.'))
        {
            if (!int.TryParse(step, out int childIndex)) return false;
            if (top && (childIndex < 0 || childIndex >= activeSceneRootCount)) return false;
            if (childIndex < 0 || childIndex >= current.childCount) return false;
            current = current.GetChild(childIndex);
            top = false;
        }
        node = current;
        return node != null;
    }

    /// <summary>Rooms load demo scenes as "demo-&lt;scene&gt;"; locators carry the
    /// bare scene id.</summary>
    private static bool SceneMatches(string modelId, string sceneId)
    {
        string expected = modelId.StartsWith("demo-", StringComparison.OrdinalIgnoreCase)
            ? modelId.Substring("demo-".Length)
            : modelId;
        return string.Equals(expected, sceneId, StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>
    /// Brings the shell nodes that merely hang off a prop - a cabinet door
    /// exported beside its cabinet - into the prop so they travel with it.
    ///
    /// The ownership is taken from the server's map rather than guessed from
    /// names: the bundled scenes pair unrelated props that share a name prefix
    /// ("Workdesk" / "Workdesk_extension", "Plate" / "Plate_set"), and a name
    /// rule would swallow them into the wrong prop.
    /// </summary>
    private void AttachDemoParts(string prefab, Transform root)
    {
        if (!demoShellParts.TryGetValue(prefab, out List<string> parts)) return;
        foreach (string locator in parts)
        {
            if (!TryResolveDemoNode(locator, out Transform part))
            {
                Debug.LogWarning($"[ObjLoaderManager] 示例家具部件未定位到: {locator}");
                continue;
            }
            GameObject partCopy = Instantiate(part.gameObject);
            partCopy.name = part.name;
            partCopy.SetActive(true);
            partCopy.transform.SetParent(root, true);
            part.gameObject.SetActive(false);
        }
    }

    public void NormalizeFurnitureModel(GameObject parent)
    {
        if (!TryGetLocalRendererBounds(parent, out Bounds bounds)) return;
        Vector3 offset = new Vector3(-bounds.center.x, -bounds.min.y, -bounds.center.z);
        foreach (Transform child in parent.transform) child.localPosition += offset;
        parent.transform.localScale = Vector3.one;
        parent.transform.position = ConstrainFurniturePosition(
            parent.transform.position,
            bounds.size,
            parent.transform.eulerAngles.y);
        parent.transform.rotation = Quaternion.Euler(0f, parent.transform.eulerAngles.y, 0f);
        if (parent.GetComponentsInChildren<Collider>(true).Length == 0)
        {
            var collider = parent.AddComponent<BoxCollider>();
            collider.center = new Vector3(0f, bounds.size.y * 0.5f, 0f);
            collider.size = bounds.size;
        }
    }

    public Vector3 ConstrainFurniturePosition(Vector3 position, Vector3 localSize, float yawDegrees)
    {
        position.y = 0f;
        if (!HasActiveRoomBounds) return position;

        float yaw = yawDegrees * Mathf.Deg2Rad;
        float footprintX = Mathf.Abs(Mathf.Cos(yaw) * localSize.x)
            + Mathf.Abs(Mathf.Sin(yaw) * localSize.z);
        float footprintZ = Mathf.Abs(Mathf.Sin(yaw) * localSize.x)
            + Mathf.Abs(Mathf.Cos(yaw) * localSize.z);
        float limitX = Mathf.Max(0f, activeRoomBounds.extents.x - footprintX * 0.5f - 0.05f);
        float limitZ = Mathf.Max(0f, activeRoomBounds.extents.z - footprintZ * 0.5f - 0.05f);
        position.x = Mathf.Clamp(position.x, activeRoomBounds.center.x - limitX,
            activeRoomBounds.center.x + limitX);
        position.z = Mathf.Clamp(position.z, activeRoomBounds.center.z - limitZ,
            activeRoomBounds.center.z + limitZ);
        return position;
    }

    public bool IsValidRoomFloorHit(RaycastHit hit)
    {
        if (!HasActiveRoomBounds || hit.collider == null) return false;
        if (!hit.collider.transform.IsChildOf(activeRoomRoot.transform)) return false;
        if (Vector3.Dot(hit.normal.normalized, Vector3.up) < 0.65f) return false;
        if (Mathf.Abs(hit.point.y) > 0.35f) return false;
        return hit.point.x >= activeRoomBounds.min.x && hit.point.x <= activeRoomBounds.max.x
            && hit.point.z >= activeRoomBounds.min.z && hit.point.z <= activeRoomBounds.max.z;
    }

    public bool IsRoomCollider(Collider collider) => activeRoomRoot != null && collider != null
        && collider.transform.IsChildOf(activeRoomRoot.transform);

    public void ClearActiveRoom(GameObject room = null)
    {
        if (room != null && room != activeRoomRoot) return;
        activeRoomRoot = null;
        activeRoomBounds = default;
        // Drop the demo prop lookup frame with the shell it belongs to.
        activeSceneRoot = null;
        activeSceneRootCount = 0;
        activeRoomModelId = null;
        demoShellScene = null;
        demoShellLocators.Clear();
        demoShellParts.Clear();
    }

    public static Vector3 GetLocalRendererSize(GameObject root)
    {
        return TryGetLocalRendererBounds(root, out Bounds bounds) ? bounds.size : Vector3.one;
    }

    private static bool TryGetLocalRendererBounds(GameObject root, out Bounds localBounds)
    {
        Renderer[] renderers = root.GetComponentsInChildren<Renderer>(false);
        localBounds = default;
        if (renderers.Length == 0) return false;

        bool initialized = false;
        foreach (Renderer renderer in renderers)
        {
            Bounds world = renderer.bounds;
            Vector3 min = world.min;
            Vector3 max = world.max;
            for (int i = 0; i < 8; i++)
            {
                Vector3 worldCorner = new Vector3(
                    (i & 1) == 0 ? min.x : max.x,
                    (i & 2) == 0 ? min.y : max.y,
                    (i & 4) == 0 ? min.z : max.z);
                Vector3 localCorner = root.transform.InverseTransformPoint(worldCorner);
                if (!initialized)
                {
                    localBounds = new Bounds(localCorner, Vector3.zero);
                    initialized = true;
                }
                else localBounds.Encapsulate(localCorner);
            }
        }
        return initialized;
    }

    private static void CreateDemoShellPart(Transform parent, string name,
        Vector3 localPosition, Vector3 localScale, Color color)
    {
        GameObject part = GameObject.CreatePrimitive(PrimitiveType.Cube);
        part.name = name;
        part.layer = parent.gameObject.layer;
        part.tag = "Readonly";
        part.transform.SetParent(parent, false);
        part.transform.localPosition = localPosition;
        part.transform.localRotation = Quaternion.identity;
        part.transform.localScale = localScale;

        Renderer renderer = part.GetComponent<Renderer>();
        Shader shader = Shader.Find("Universal Render Pipeline/Lit");
        if (renderer != null && shader != null)
        {
            Material material = new Material(shader) { color = color };
            material.SetFloat("_Smoothness", 0.05f);
            renderer.sharedMaterial = material;
            renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.On;
            renderer.receiveShadows = true;
        }
    }

    //翻转三角形面片
    private int[] ResetTriangles(int[] triangles)
    {
        for (int i = 0; i < triangles.Length; i += 3)
        {
            int t = triangles[i];
            triangles[i] = triangles[i + 2];
            triangles[i + 2] = t;
        }

        return triangles;
    }

    /// <summary>
    /// 创建贴合mesh外形的碰撞体
    /// </summary>
    private void CreateMeshCollider(GameObject parent)
    {
        // 获取所有子物体的MeshFilter
        MeshFilter[] meshFilters = parent.GetComponentsInChildren<MeshFilter>();

        Debug.Log($"[ObjLoaderManager] CreateMeshCollider开始: parent={parent.name}, 子物体MeshFilter数量={meshFilters.Length}");

        if (meshFilters.Length == 0)
        {
            Debug.LogWarning("[ObjLoaderManager] 没有找到MeshFilter，无法创建MeshCollider");
            return;
        }

        // 收集有效的mesh，只包含有数据的
        List<CombineInstance> validCombines = new List<CombineInstance>();
        for (int i = 0; i < meshFilters.Length; i++)
        {
            Mesh mesh = meshFilters[i].sharedMesh;
            Debug.Log($"[ObjLoaderManager] MeshFilter[{i}]: name={meshFilters[i].name}, mesh={(mesh != null ? mesh.name : "null")}, vertices={(mesh != null ? mesh.vertexCount : 0)}");
            if (mesh != null && mesh.vertexCount > 0)
            {
                CombineInstance ci = new CombineInstance();
                ci.mesh = mesh;
                // 子物体localPosition=Vector3.zero, localRotation=Quaternion.identity
                // 所以顶点已经在父物体的局部空间中，使用单位矩阵
                ci.transform = Matrix4x4.identity;
                validCombines.Add(ci);
            }
        }

        Debug.Log($"[ObjLoaderManager] 有效mesh数量: {validCombines.Count}");

        if (validCombines.Count == 0)
        {
            Debug.LogWarning("[ObjLoaderManager] 没有有效的mesh用于合并碰撞体");
            return;
        }

        // 计算合并后的顶点数
        int totalVertexCount = 0;
        foreach (var ci in validCombines)
        {
            totalVertexCount += ci.mesh.vertexCount;
        }

        // 创建合并后的mesh
        Mesh combinedMesh = new Mesh();
        
        // 检查顶点数是否超过UInt16上限，如果超过则使用UInt32索引格式
        // 注意：必须在调用CombineMeshes之前设置indexFormat
        if (totalVertexCount > 65535)
        {
            combinedMesh.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
            Debug.Log($"[ObjLoaderManager] 顶点数超过65535，使用UInt32索引格式");
        }
        
        combinedMesh.CombineMeshes(validCombines.ToArray(), true, false);

        Debug.Log($"[ObjLoaderManager] 合并后mesh: vertexCount={combinedMesh.vertexCount}, triangleCount={combinedMesh.triangles.Length / 3}, indexFormat={combinedMesh.indexFormat}");

        // 验证合并后的mesh是否有效
        if (combinedMesh.vertexCount == 0)
        {
            Debug.LogError("[ObjLoaderManager] 合并mesh失败，顶点数为0");
            return;
        }

        Rigidbody colRigidbody = parent.AddComponent<Rigidbody>();
        colRigidbody.isKinematic = true;
        colRigidbody.useGravity = false;

        MeshFilter combinedMeshFilter = parent.AddComponent<MeshFilter>();
        combinedMeshFilter.mesh = combinedMesh;

        // 移除旧的Collider（如果存在）
        Collider oldCollider = parent.GetComponent<Collider>();
        if (oldCollider != null)
        {
            Debug.Log($"[ObjLoaderManager] 移除旧Collider: {oldCollider.GetType().Name}");
            Destroy(oldCollider);
        }

        // 添加MeshCollider
        MeshCollider meshCollider = parent.AddComponent<MeshCollider>();
        meshCollider.sharedMesh = combinedMesh;
        meshCollider.convex = true; // 必须为凸才能配合非kinematic Rigidbody使用

        // 获取或确保Rigidbody，解除kinematic让重力生效
        Rigidbody rb = parent.GetComponent<Rigidbody>();
        if (rb == null)
        {
            rb = parent.AddComponent<Rigidbody>();
        }
        rb.mass = 10f;
        rb.useGravity = true;
        rb.interpolation = RigidbodyInterpolation.Interpolate;
        rb.collisionDetectionMode = CollisionDetectionMode.Continuous;
        rb.isKinematic = false;

        Debug.Log($"[ObjLoaderManager] MeshCollider(convex)创建完成: 顶点数={combinedMesh.vertexCount}, Rigidbody: mass=10, gravity=true, interpolate, continuous");
    }

    /// <summary>
    /// 检查mesh是否为凸体（简单检查）
    /// </summary>
    private bool CheckMeshIsConvex(Mesh mesh)
    {
        // 简单判断：如果mesh的面数太多，可能不是凸体
        // 凸体可以用Convex MeshCollider，性能更好
        // 实际判断需要复杂的凸包算法，这里用简化判断

        int triangleCount = mesh.triangles.Length / 3;

        // 简单阈值：少于500面的认为可能是凸体
        // 这是一个经验值，实际需要更精确的凸包检测算法
        return triangleCount < 500;
    }
}
