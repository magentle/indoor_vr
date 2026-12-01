using System.IO;
using LayoutLLM;
using Newtonsoft.Json;
using UnityEditor;
using UnityEngine;

namespace Tools
{
    #if UNITY_EDITOR
    public class LayoutLoader : EditorWindow
    {
        private static LayoutLoader window; //窗口实例对象，必须是一个static
        private string _selectedFilePath = "未选择文件";
        public string server = "http://127.0.0.1:15000";
        
        [MenuItem("Tools/Layout Loader Tools")] //定义菜单栏位置
        public static void OpenWindow() //打开窗口函数，必须是static
        {
            window = GetWindow<LayoutLoader>(false, "Layout Loader Tools", true); //实例化窗口
            window.Show(); //显示窗口
        }

        /// <summary>
        /// 窗口内显示的GUI面板
        /// </summary>
        private void OnGUI()
        {
            GUILayout.Label("选择文件", EditorStyles.boldLabel);
            if (GUILayout.Button("选择文件"))
            {
                SelectFile();
            }

            GUILayout.BeginHorizontal();
            GUILayout.Label("Layout文件路径:", EditorStyles.boldLabel);
            var str = GUILayout.TextArea($"{_selectedFilePath}");
            GUILayout.EndHorizontal();

            _selectedFilePath = str;

            GUILayout.Space(50);
            var load = GUILayout.Button("Load Layout", GUILayout.Height(20));
            if (load)
            {
                LoadLayout();
            }
        }

        private void SelectFile()
        {
            // 打开文件选择面板
            string path = EditorUtility.OpenFilePanel(
                "选择文件", // 对话框标题
                Application.dataPath, // 默认起始路径（Assets文件夹）
                "" // 允许所有文件类型（或指定如 "json;png"）
            );

            if (!string.IsNullOrEmpty(path))
            {
                _selectedFilePath = path;
                Debug.Log($"已选择文件: {path}");

                // 如果文件在 Assets 目录内，转换为相对路径
                if (path.StartsWith(Application.dataPath))
                {
                    string relativePath = "Assets" + path.Substring(Application.dataPath.Length);
                    Debug.Log($"相对路径: {relativePath}");
                }
            }
        }

        public void LoadLayout()
        {
            ObjLoaderManager.Singleton.ResetScene();
            if (File.Exists(_selectedFilePath))
            {
                string jsonContent = File.ReadAllText(_selectedFilePath);
                LayoutLLMDto.RoomData data = JsonConvert.DeserializeObject<LayoutLLMDto.RoomData>(jsonContent);
                if (data != null)
                {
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
                        ObjLoaderManager.Singleton.LoadModelRemote(server, roomObject.modelId,
                            pos,
                            rotation,
                            new Vector3(1, 1, 1)).GetAwaiter().GetResult();
                    }
                }
                else
                {
                    Debug.LogError("Failed to load layout data.");
                }
            }
        }

        public Quaternion TransformRotation(string rotation)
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
    }
    #endif
}