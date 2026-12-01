using System.Collections.Generic;
using Cysharp.Threading.Tasks;
using EasyButtons;
using RoomDTO;
using UnityEngine;
using UnityEngine.Networking;
using Newtonsoft.Json;
using System;
using LayoutLLM;
using Unity.Mathematics;


struct PostData
{
    public string content;
    public string token;

    public PostData(string content, string token)
    {
        this.content = content;
        this.token = token;
    }
}

public class FurnitureManager : MonoBehaviour
{
    // Start is called before the first frame update
    public GameObject TestCube;
    public string Token;

    // 后端接口地址
    public string backendUrl = "http://172.31.233.146:15005";

    // 序列化数据
    public DataCollect dataCollect;

    //public string backendUrl = "http://localhost:5000/recognize";

    public GameObject RoomFloor;
    public GameObject RoomWall;
    public GameObject RoomWall2;

    public GameObject RoomLight;

    public void Awake()
    {
        // WebGLInput.captureAllKeyboardInput = false;
#if !UNITY_EDITOR && UNITY_WEBGL
        // disable WebGLInput.captureAllKeyboardInput so elements in web page can handle keyboard inputs
        WebGLInput.captureAllKeyboardInput = false;
#endif
    }

    void Start()
    {
    }


    // 前端调用设置Token
    public void SetToken(string t)
    {
        Token = t;
    }

    // 前端控制webgl输入捕捉
    public void ControlWebInput(string stat)
    {
#if !UNITY_EDITOR
        if (stat == "1")
        {
            WebGLInput.captureAllKeyboardInput = false;
        }
        else
        {
            WebGLInput.captureAllKeyboardInput = true;
        }
#endif
    }

    [Button]
    public void TurnOnGizmo()
    {
        foreach (var colliderGizmo in ObjLoaderManager.Singleton.ObjStore.GetComponentsInChildren<BoxColliderGizmo>())
        {
            colliderGizmo.enabled = true;
        }
    }
    [Button]
    public void TurnOffGizmo()
    {
        foreach (var colliderGizmo in ObjLoaderManager.Singleton.ObjStore.GetComponentsInChildren<BoxColliderGizmo>())
        {
            colliderGizmo.enabled = false;
        }
    }
    [Button]
    public async UniTask GenerateLayoutLLM(string content, bool templateRoom = false)
    {
        PostData postData = new PostData(content, Token);
        var jsonData = JsonConvert.SerializeObject(postData);

        var url = backendUrl + "/recognize_llm";
        if (templateRoom)
        {
            url = backendUrl + "/template_room";
        }

        // 打开进度条
        ProgressBarManager.Singleton.EnableProgressBar(true);

        UnityWebRequest request = UnityWebRequest.Post(url, jsonData, "application/json");
        await request.SendWebRequest().ToUniTask();

        if (request.result != UnityWebRequest.Result.Success)
        {
            Debug.LogError(request.error);

            return;
        }
        else // 处理接口数据。具体数据Json格式可以Debug.Log看一下
        {
            ObjLoaderManager.Singleton.ResetScene();


            var res = request.downloadHandler.text;

            LayoutLLMDto.RoomData data = JsonConvert.DeserializeObject<LayoutLLMDto.RoomData>(res);


            if (data != null)
            {
                List<UniTask> waitList = new List<UniTask>();

                Debug.Log("Layout data loaded successfully.");
                // 在这里处理加载的数据，例如创建房间、物体等
                // 你可以使用 data.room_information 和 data.objects_in_room 来创建场景中的对象
                foreach (var roomObject in data.objectsInRoom)
                {
                    Debug.Log($"Object Name: {roomObject.objectName}");
                    Debug.Log($"Position: {string.Join(", ", roomObject.position)}");
                    Debug.Log($"Rotation: {string.Join(", ", roomObject.rotation)}");
                    Debug.Log($"Scale: {string.Join(", ", roomObject.scale)}");

                    var rotation = Quaternion.Euler(new Vector3(roomObject.rotation[0], roomObject.rotation[1], roomObject.rotation[2]));
                    if (roomObject.position.Length != 3) continue;

                    var pos = new Vector3(roomObject.position[0], roomObject.position[1],
                        roomObject.position[2]);
                    // pos -= new Vector3(2, 0, 2);
                    var a = ObjLoaderManager.Singleton.LoadModelRemote(backendUrl, roomObject.modelId,
                        pos,
                        rotation,
                        new Vector3(1, 1, 1));
                    waitList.Add(a);
                }

                await UniTask.WhenAll(waitList);

                // 为生成的家具设置VR交互和网络同步
                foreach (var roomObject in data.objectsInRoom)
                {
                    SetupVRFurnitureSync(roomObject.modelId);
                }

                // 隐藏进度条
                ProgressBarManager.Singleton.EnableProgressBar(false);
            }
        }
    }
    
    /// <summary>
    /// 为生成的家具设置网络同步
    /// </summary>
    private void SetupVRFurnitureSync(string modelId)
    {
        // 查找刚生成的模型（ObjLoaderManager会以model_id作为GameObject名称）
        GameObject furnitureObj = null;
        
        // 在ObjStore中查找
        if (ObjLoaderManager.Singleton != null && ObjLoaderManager.Singleton.ObjStore != null)
        {
            Transform found = ObjLoaderManager.Singleton.ObjStore.transform.Find(modelId);
            if (found != null)
            {
                furnitureObj = found.gameObject;
            }
        }
        
        // 如果没找到，尝试在整个场景中查找
        if (furnitureObj == null)
        {
            var foundObj = GameObject.Find(modelId);
            if (foundObj != null)
            {
                furnitureObj = foundObj;
            }
        }
        
        if (furnitureObj == null)
        {
            Debug.LogWarning($"[FurnitureManager] 未找到模型对象: {modelId}，无法设置同步");
            return;
        }
        
        // 添加VRInteractable组件
        var interactable = furnitureObj.GetComponent<VRInteractable>();
        if (interactable == null)
        {
            interactable = furnitureObj.AddComponent<VRInteractable>();
        }
        
        // 使用家具自己的model_id作为objectId注册到服务器
        interactable.Initialize(modelId, modelId, furnitureObj.transform.position, furnitureObj.transform.rotation, furnitureObj.transform.localScale, false);
        
        Debug.Log($"[FurnitureManager] 已为模型 {modelId} 设置网络同步，ID: {modelId}");
    }

    Quaternion TransformRotation(string rotation)
    {
        switch (rotation)
        {
            case "+z":
                return Quaternion.identity;
            case "-z":
                return Quaternion.Euler(0, -180, 0);
            case "+x":
                return Quaternion.Euler(0, 90, 0);
            case "-x":
                return Quaternion.Euler(0, -90, 0);
            default:
                Debug.LogWarning($"Transform Rotation with invalid rotation description {rotation}");
                return Quaternion.identity;
        }
    }

    [Button]

    // GenerateLayout 生成布局
    public async UniTask GenerateLayout(string content)
    {
        PostData postData = new PostData(content, Token);
        var jsonData = JsonConvert.SerializeObject(postData);

        var url = backendUrl + "/recognize";

        // 打开进度条
        ProgressBarManager.Singleton.EnableProgressBar(true);

        UnityWebRequest request = UnityWebRequest.Post(url, jsonData, "application/json");
        await request.SendWebRequest().ToUniTask();

        if (request.result != UnityWebRequest.Result.Success)
        {
            Debug.LogError(request.error);

            return;
        }
        else // 处理接口数据。具体数据Json格式可以Debug.Log看一下
        {
            var res = request.downloadHandler.text;
            dataCollect = JsonConvert.DeserializeObject<DataCollect>(res);

            // 初始化进度条，得到家居的数量
            var nodeLength = 0;
            dataCollect.Layout.Levels[0].Nodes.ForEach(node =>
            {
                if (node.Type == "Object") nodeLength++;
            });

            float increment = 1f / nodeLength;
            LayoutProgress layoutProgress = new LayoutProgress(increment);

            // 清空原有物体
            foreach (Transform child in ObjLoaderManager.Singleton.ObjStore.transform)
            {
                if (child.gameObject.tag == "Readonly") continue;

                Destroy(child.gameObject);
            }

            List<UniTask> waitList = new List<UniTask>();
            foreach (var node in dataCollect.Layout.Levels[0].Nodes)
            {
                // 解析布局信息中TRS矩阵
                if (node.Type != "Object") continue;
                var transformMatrix = TransferTransformMatrix(node.Transform);

                node.Position = transformMatrix.GetPosition();
                node.Rotation = transformMatrix.rotation;
                node.Scale = transformMatrix.lossyScale;

                var a = ObjLoaderManager.Singleton.LoadModelRemote(backendUrl, node.ModelId,
                    node.Position,
                    node.Rotation, node.Scale, layoutProgress);
                waitList.Add(a);
            }

            // 生成房间样式
            // GenerateRoomBox(dataCollect.Layout);
            GenerateRoomLight(dataCollect);

            await UniTask.WhenAll(waitList);

            // 为生成的家具设置VR交互和网络同步
            foreach (var node in dataCollect.Layout.Levels[0].Nodes)
            {
                if (node.Type == "Object")
                {
                    SetupVRFurnitureSync(node.ModelId);
                }
            }

            // 隐藏进度条
            ProgressBarManager.Singleton.EnableProgressBar(false);
            // 收集数据
            DataUpload(dataCollect);
        }
    }

    void TestGenerateFloor()
    {
        Room room = new Room();
        room.Bbox = new Bbox();
        room.Bbox.Max = new List<float>()
        {
            10,
            10,
            10
        };
        room.Bbox.Min = new List<float>()
        {
            -1,
            -1,
            -1
        };
        GenerateFloor(room);
    }

    // generateFloor 根据生成的信息返回包围盒
    public void GenerateFloor(Room r)
    {
        GameObject floor = new GameObject("box");
        // floor.transform.parent = ObjLoaderManager.Singleton.ObjStore.transform;
        var mf = floor.AddComponent<MeshFilter>();
        var mr = floor.AddComponent<MeshRenderer>();
        mf.mesh.Clear();
        mr.material =
            new Material(Shader.Find("Universal Render Pipeline/Lit"));

        var height = r.Bbox.Max[1];
        var max = new Vector2(r.Bbox.Max[0], r.Bbox.Max[2]);
        var min = new Vector2(r.Bbox.Min[0], r.Bbox.Min[2]);
        var vert = new Vector3[]
        {
            // 
            new(max.x, 0, max.y), new(max.x, 0, min.y), new(min.x, 0, min.y), new(min.x, 0, max.y),
            // 
            new(max.x, height, max.y), new(max.x, height, min.y), new(min.x, height, min.y), new(min.x, height, max.y),
        };
        /*
         * 3(7  0(4
         * 2(6  1(5
         */
        // Debug.Log("test");
        // Debug.Log(r.Bbox.Max[0] + " " + 0 + " " + (float)r.Bbox.Max[2]);
        // Debug.Log(r.Bbox.Min[0] + " " + 0 + " " + (float)r.Bbox.Min[2]);
        var tri = new int[]
        {
            0, 1, 2, 0, 2, 3, 0, 4, 1, 4, 5, 1, 3, 7, 0, 7, 4, 0,

            // 3, 7, 2, 
            // 7, 6, 2,
            // 2, 6, 1,
            // 6, 5, 1,
        };
        mf.mesh.vertices = vert;
        mf.mesh.triangles = tri;

        mf.mesh.RecalculateNormals();
        mf.mesh.RecalculateBounds();

        floor.transform.parent = ObjLoaderManager.Singleton.ObjStore.transform;
    }

    void GenerateRoomBox(Room r)
    {
        void InstanceFloor(Vector3 pos, Quaternion q, Vector3 scale)
        {
            var wall = Instantiate(RoomWall, pos, q);
            wall.transform.localScale = scale;
            wall.transform.parent = ObjLoaderManager.Singleton.ObjStore.transform;
        }

        var height = r.Bbox.Max[1];
        var max = new Vector2(r.Bbox.Max[0], r.Bbox.Max[2]);
        var min = new Vector2(r.Bbox.Min[0], r.Bbox.Min[2]);

        // 根据布局信息生成地板和墙，并根据布局信息适当扩大房间
        Vector2 scaleXZ = 2f * (max - min);
        Vector2 center = 0.5f * (max + min);
        Vector3 roomPosition = new Vector3(center.x, 0, center.y);
        Vector3 roomScale = new Vector3(scaleXZ.x, 0.01f, scaleXZ.y);

        RoomFloor.transform.localScale = roomScale;
        RoomFloor.transform.position = roomPosition;

        RoomWall.transform.position = roomPosition + new Vector3(0, 0, 0.5f * roomScale.z);
        RoomWall.transform.localScale = roomScale;

        // var roomFloor = Instantiate(RoomFloor, roomPosition, Quaternion.identity);
        // roomFloor.transform.localScale = roomScale;
        // roomFloor.transform.parent = ObjLoaderManager.Singleton.ObjStore.transform;

        // // 生成4面墙
        // for (int i = 0; i < 2; i++)
        // {
        //     GameObject wall;
        //     if (i == 0)
        //         InstanceFloor(roomPosition + new Vector3(0, 0, 0.5f * roomScale.z), Quaternion.Euler(90, 0, 0),
        //             roomScale);
        //     else if (i == 1)
        //         InstanceFloor(roomPosition + new Vector3(0, 0, -0.5f * roomScale.z), Quaternion.Euler(90, 0, 0),
        //             roomScale);
        //     else if (i == 2)
        //         InstanceFloor(roomPosition + new Vector3(0.5f * roomScale.x, 0, 0), Quaternion.Euler(90, 90, 0),
        //             new Vector3(scaleXZ.y, 0.01f, scaleXZ.y));
        //     else
        //         InstanceFloor(roomPosition + new Vector3(-0.5f * roomScale.x, 0, 0), Quaternion.Euler(90, 90, 0),
        //             new Vector3(scaleXZ.y, 0.01f, scaleXZ.y));
        // }
    }

    void GenerateRoomLight(DataCollect dataCollect)
    {
        for (int i = 0; i < dataCollect.FurnCatList.Count; i++)
        {
            var furn = dataCollect.FurnCatList[i];
            if (furn == "chandelier" || furn == "indoor_lamp" || furn == "floor_lamp")
            {
                // 这里+1是跳过第0个Room节点
                var lightNode = dataCollect.Layout.Levels[0].Nodes[i + 1];
                var pos = TransferTransformMatrix(lightNode.Transform).GetPosition();

                // hardcode 落地灯的模型，灯泡在位置上方 TODO 12.13，这里用代码的方式计算物体的几何中心，来设置灯的位置
                if (furn == "floor_lamp") pos += new Vector3(0, 1.1f, 0);

                var light = Instantiate(RoomLight, pos, quaternion.identity);
                light.transform.parent = ObjLoaderManager.Singleton.ObjStore.transform;
            }
        }
    }


    // 上传布局数据到服务器，收集
    async UniTask DataUpload(DataCollect dataCollect)
    {
        var jsonConverts = new JsonConverter[]
        {
            new VectorConverter()
        };
        var setting = new JsonSerializerSettings
        {
            ContractResolver = new Newtonsoft.Json.Serialization.CamelCasePropertyNamesContractResolver(),
            Converters = jsonConverts,
            // ContractResolver = new Newtonsoft.Json.Serialization.CamelCasePropertyNamesContractResolver(),
        };

        var jsonData = JsonConvert.SerializeObject(dataCollect, setting);

        var url = backendUrl + "/dataset_upload";

        UnityWebRequest request = UnityWebRequest.Post(url, jsonData, "application/json");
        await request.SendWebRequest();
    }

    // SaveLayout保存布局
    [Button]
    public async UniTask Save()
    {
        Debug.Log("save layout");
        List<UniTask> waitList = new List<UniTask>();

        waitList.Add(updateData());
        waitList.Add(HistoryUpload());
        await UniTask.WhenAll(waitList);
    }

    async UniTask HistoryUpload()
    {
        var jsonConverts = new JsonConverter[]
        {
            new VectorConverter()
        };
        var setting = new JsonSerializerSettings
        {
            ContractResolver = new Newtonsoft.Json.Serialization.CamelCasePropertyNamesContractResolver(),
            Converters = jsonConverts,
            // ContractResolver = new Newtonsoft.Json.Serialization.CamelCasePropertyNamesContractResolver(),
        };

        var jsonData = JsonConvert.SerializeObject(dataCollect, setting);
        Debug.Log(jsonData);

        var url = backendUrl + "/history_upload";
        // var url = testUrl + "/history_upload";

        UnityWebRequest request = UnityWebRequest.Post(url, jsonData, "application/json");
        await request.SendWebRequest();
    }

    async UniTask updateData()
    {
        List<UniTask> waitList = new List<UniTask>();
        List<Node> newNodes = new List<Node>
        {
        };

        // 更新dataCollect中的Nodes内容
        // 遍历dataCollect中的每个Level
        foreach (var level in dataCollect.Layout.Levels)
        {
            // 移除所有Type为"Object"的Node
            level.Nodes.RemoveAll(node => node.Type == "Object");
        }

        foreach (Transform child in ObjLoaderManager.Singleton.ObjStore.transform)
        {
            if (child.gameObject.tag == "Readonly" || child.gameObject.name == "box")
            {
                continue;
            }

            Matrix4x4 transformMatrix = Matrix4x4.identity;
            transformMatrix.SetTRS(child.transform.position, child.transform.rotation, child.transform.localScale);
            //for (int i = 0; i < 16; i++)
            //{
            //    Debug.Log(transformMatrix[i] + " ");
            //}

            Node newNode = new Node();
            newNode.Bbox = new Bbox();
            newNode.Transform = new List<float>();
            newNode.Materials = new List<string>();

            // 设置Node的其他属性
            newNode.Id = child.gameObject.name;
            newNode.Materials = null; // 添加材料列表
            newNode.ModelId = child.gameObject.name;
            newNode.Type = "Object";
            newNode.Valid = "1";
            for (int i = 0; i < 16; i++)
            {
                newNode.Transform.Add(transformMatrix[i]);
            }

            dataCollect.Layout.Levels[0].Nodes.Add(newNode);
        }

        await UniTask.WhenAll(waitList);
    }

    public void setDataCollect(DataCollect dataCollect)
    {
        this.dataCollect = dataCollect;
    }


    public Matrix4x4 TransferTransformMatrix(List<float> array)
    {
        Matrix4x4 transformMatrix = Matrix4x4.identity;

        for (int i = 0; i < 4; i++)
        {
            var j = i * 4;
            transformMatrix.SetColumn(i,
                new Vector4(array[j], array[j + 1], array[j + 2],
                    array[j + 3]));
        }

        return transformMatrix;
    }
}
