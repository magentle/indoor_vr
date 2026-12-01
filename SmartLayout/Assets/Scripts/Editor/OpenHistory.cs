using System.Collections;
using System.Collections.Generic;
using Cysharp.Threading.Tasks;
using EasyButtons;
using Newtonsoft.Json;
using RoomDTO;
using UnityEngine;
using UnityEngine.Networking;

public class OpenHistory : MonoBehaviour
{
    public GameObject furnitureManagerGameObject;

    // Start is called before the first frame update
    public GameObject TestCube;
    public string Token;

    private DataCollect dataCollect;

    // 后端接口地址
    public string backendUrl = "http://172.31.233.146:15005";

    //public string testUrl = "http://localhost:5001";
    public void Awake()
    {
        // WebGLInput.captureAllKeyboardInput = false;
#if !UNITY_EDITOR && UNITY_WEBGL
        // disable WebGLInput.captureAllKeyboardInput so elements in web page can handle keyboard inputs
        WebGLInput.captureAllKeyboardInput = false;
#endif
    }


    [Button]
    public async UniTask Open(string content)
    {
        // var localTest = "{\n\t\"layout\": {\n\t\t\"bbox\": {\n\t\t\t\"max\": [1.41876674, 2.5, 2.08103013],\n\t\t\t\"min\": [-1.36212611, 0.0, -2.02438951]\n\t\t},\n\t\t\"front\": [0.0, 0.0, 1.0],\n\t\t\"id\": \"Bed_Full_Room0\",\n\t\t\"levels\": [\n\t\t\t{\n\t\t\t\t\"bbox\": {\n\t\t\t\t\t\"max\": [1.41876674, 2.5, 2.08103013],\n\t\t\t\t\t\"min\": [-1.36212611, 0.0, -2.02438951]\n\t\t\t\t},\n\t\t\t\t\"id\": \"0\",\n\t\t\t\t\"nodes\": [\n\t\t\t\t\t{\n\t\t\t\t\t\t\"position\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0 },\n\t\t\t\t\t\t\"rotation\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0, \"w\": 0.0 },\n\t\t\t\t\t\t\"scale\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0 },\n\t\t\t\t\t\t\"bbox\": {\n\t\t\t\t\t\t\t\"max\": [1.41876674, 2.5, 2.08103013],\n\t\t\t\t\t\t\t\"min\": [-1.36212611, 0.0, -2.02438951]\n\t\t\t\t\t\t},\n\t\t\t\t\t\t\"id\": \"0_0\",\n\t\t\t\t\t\t\"materials\": null,\n\t\t\t\t\t\t\"modelId\": \"fr_0rm_0\",\n\t\t\t\t\t\t\"transform\": null,\n\t\t\t\t\t\t\"type\": \"Room\",\n\t\t\t\t\t\t\"valid\": \"1\"\n\t\t\t\t\t},\n\t\t\t\t\t{\n\t\t\t\t\t\t\"position\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0 },\n\t\t\t\t\t\t\"rotation\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0, \"w\": 0.0 },\n\t\t\t\t\t\t\"scale\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0 },\n\t\t\t\t\t\t\"bbox\": { \"max\": null, \"min\": null },\n\t\t\t\t\t\t\"id\": \"da0fde27-343e-40ef-bb9e-e88cfddce815\",\n\t\t\t\t\t\t\"materials\": null,\n\t\t\t\t\t\t\"modelId\": \"da0fde27-343e-40ef-bb9e-e88cfddce815\",\n\t\t\t\t\t\t\"transform\": [\n\t\t\t\t\t\t\t-0.9999537, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0,\n\t\t\t\t\t\t\t1.00218785, 0.0, -0.424795151, 0.0, -1.78414011, 1.0\n\t\t\t\t\t\t],\n\t\t\t\t\t\t\"type\": \"Object\",\n\t\t\t\t\t\t\"valid\": \"1\"\n\t\t\t\t\t},\n\t\t\t\t\t{\n\t\t\t\t\t\t\"position\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0 },\n\t\t\t\t\t\t\"rotation\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0, \"w\": 0.0 },\n\t\t\t\t\t\t\"scale\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0 },\n\t\t\t\t\t\t\"bbox\": { \"max\": null, \"min\": null },\n\t\t\t\t\t\t\"id\": \"dc00cba1-46bd-4a16-963f-bb82ad8c0fb5\",\n\t\t\t\t\t\t\"materials\": null,\n\t\t\t\t\t\t\"modelId\": \"dc00cba1-46bd-4a16-963f-bb82ad8c0fb5\",\n\t\t\t\t\t\t\"transform\": [\n\t\t\t\t\t\t\t-1.19929467e-7, 0.0, -1.00604129, 0.0, 0.0, 1.0, 0.0, 0.0,\n\t\t\t\t\t\t\t0.996605337, 0.0, -1.18804614e-7, 0.0, -0.1982379, 0.0,\n\t\t\t\t\t\t\t0.198238373, 1.0\n\t\t\t\t\t\t],\n\t\t\t\t\t\t\"type\": \"Object\",\n\t\t\t\t\t\t\"valid\": \"1\"\n\t\t\t\t\t},\n\t\t\t\t\t{\n\t\t\t\t\t\t\"position\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0 },\n\t\t\t\t\t\t\"rotation\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0, \"w\": 0.0 },\n\t\t\t\t\t\t\"scale\": { \"x\": 0.0, \"y\": 0.0, \"z\": 0.0 },\n\t\t\t\t\t\t\"bbox\": { \"max\": null, \"min\": null },\n\t\t\t\t\t\t\"id\": \"d1abbc13-d45b-4ac5-b4c5-7945871b1021\",\n\t\t\t\t\t\t\"materials\": null,\n\t\t\t\t\t\t\"modelId\": \"d1abbc13-d45b-4ac5-b4c5-7945871b1021\",\n\t\t\t\t\t\t\"transform\": [\n\t\t\t\t\t\t\t-1.20955235e-7, 0.0, -1.014646, 0.0, 0.0, 1.0, 0.0, 0.0,\n\t\t\t\t\t\t\t0.9936701, 0.0, -1.18454707e-7, 0.0, 0.0283203125, 2.22585249,\n\t\t\t\t\t\t\t0.198238373, 1.0\n\t\t\t\t\t\t],\n\t\t\t\t\t\t\"type\": \"Object\",\n\t\t\t\t\t\t\"valid\": \"1\"\n\t\t\t\t\t}\n\t\t\t\t]\n\t\t\t}\n\t\t],\n\t\t\"scaleToMeters\": 1.0,\n\t\t\"up\": [0.0, 1.0, 0.0],\n\t\t\"version\": \"LayoutEnhancer@1.0\"\n\t},\n\t\"uid\": \"aaa\",\n\t\"prompt\": \"asdfdasf\",\n\t\"operate\": \"generate\",\n\t\"furnIntList\": [],\n\t\"furnCatList\": []\n}\n";
        Debug.Log("open history layout");
        FurnitureManager furnitureManager = furnitureManagerGameObject.GetComponent<FurnitureManager>();

        PostData postData = new PostData(content, Token);
        var jsonData = JsonConvert.SerializeObject(postData);
        // var url = backendUrl + "/openhistory";
        var url = backendUrl + "/openhistory";
        UnityWebRequest request = UnityWebRequest.Post(url, jsonData, "application/json");
        await request.SendWebRequest();
        if (request.result != UnityWebRequest.Result.Success)
        {
            Debug.LogError(request.error);
        }
        else // 处理接口数据。具体数据Json格式可以Debug.Log看一下
        {
            var res = request.downloadHandler.text;
            Debug.Log(res);
            dataCollect = JsonConvert.DeserializeObject<DataCollect>(res);

            furnitureManager.setDataCollect(dataCollect); // 同步dataCollect
            List<UniTask> waitList = new List<UniTask>();
            foreach (var node in dataCollect.Layout.Levels[0].Nodes)
            {
                Matrix4x4 transformMatrix = Matrix4x4.identity;
                if (node.Type != "Object") continue;
                for (int i = 0; i < 4; i++)
                {
                    var j = i * 4;
                    transformMatrix.SetColumn(i,
                        new Vector4(node.Transform[j], node.Transform[j + 1], node.Transform[j + 2],
                            node.Transform[j + 3]));
                }

                foreach (Transform child in ObjLoaderManager.Singleton.ObjStore.transform)
                {
                    if (child.gameObject.tag == "Readonly")
                    {
                        continue;
                    }

                    Destroy(child.gameObject);
                }

                node.Position = transformMatrix.GetPosition();
                node.Rotation = transformMatrix.rotation;
                node.Scale = transformMatrix.lossyScale;


                var a = ObjLoaderManager.Singleton.LoadModelRemote(backendUrl, node.ModelId,
                    node.Position,
                    node.Rotation, node.Scale);

                waitList.Add(a);
            }

            generateFloor(dataCollect.Layout);

            // 收集数据
            // waitList.Add(DataUpload());

            await UniTask.WhenAll(waitList);
        }
    }

    // generateFloor 根据生成的信息返回包围盒
    public void generateFloor(Room r)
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
            new(max.x, 0, max.y),
            new(max.x, 0, min.y),
            new(min.x, 0, min.y),
            new(min.x, 0, max.y),
            // 
            new(max.x, height, max.y),
            new(max.x, height, min.y),
            new(min.x, height, min.y),
            new(min.x, height, max.y),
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
            0, 1, 2,
            0, 2, 3,
            0, 4, 1,
            4, 5, 1,
            3, 7, 0,
            7, 4, 0,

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

    // Start is called before the first frame update
    void Start()
    {
    }

    // Update is called once per frame
    void Update()
    {
    }
}