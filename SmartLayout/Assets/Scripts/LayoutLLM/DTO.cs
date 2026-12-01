using System;
using System.Collections.Generic;
using Newtonsoft.Json;

namespace LayoutLLM
{
    public class LayoutLLMDto
    {
        [Serializable]
        public class RoomData
        {
            [JsonProperty("room_information")] public RoomInformation roomInformation;

            [JsonProperty("objects_in_room")] public List<RoomObject> objectsInRoom;
            // public AdjacencyData adjacency;
        }

        [Serializable]
        public class RoomInformation
        {
            public float[] room_size; // [length, width, height]
        }

        [Serializable]
        public class RoomObject
        {
            [JsonProperty("object_name")] public string objectName;
            [JsonProperty("object_information")] public ObjectInformation objectInformation;
            [JsonProperty("model_id")] public string modelId;

            public float[] position; // [x, y, z]
            public float[] rotation; // [x, y, z] 欧拉角
            public float[] scale;
            public List<float> bb_box; // 边界框（可能需要转换为Vector3[]）
        }

        [Serializable]
        public class ObjectInformation
        {
            [JsonProperty("super_category")] public string superCategory;
            public string category;
            public string style;
            public string themes;
            public string material;
            public string theme;
        }

        [Serializable]
        public class AdjacencyData
        {
            public string[] object_name; // 邻接对象名称数组
            public int[][] adjacency_matrix; // 邻接矩阵（二维数组）
        }
    }
}