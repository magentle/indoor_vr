using System;
using System.Collections;
using System.Collections.Generic;
using JetBrains.Annotations;
using UnityEngine;

namespace RoomDTO
{
    [Serializable]
    public class Node
    {
        public Bbox Bbox { get; set; }
        public string Id { get; set; }
        public List<string> Materials { get; set; }
        public string ModelId { get; set; }
        public List<float> Transform { get; set; }
        public string Type { get; set; }
        public string Valid { get; set; }

        public Vector3 Position;
        public Quaternion Rotation;
        public Vector3 Scale;
    }

    [Serializable]
    public class Level
    {
        public Bbox Bbox { get; set; }
        public string Id { get; set; }
        public List<Node> Nodes { get; set; }
    }

    [Serializable]
    public class Room
    {
        public Bbox Bbox { get; set; }
        public List<double> Front { get; set; }
        public string Id { get; set; }
        public List<Level> Levels { get; set; }
        public double ScaleToMeters { get; set; }
        public List<double> Up { get; set; }
        public string Version { get; set; }
    }

    [Serializable]
    public class Bbox
    {
        public List<float> Max { get; set; }
        public List<float> Min { get; set; }
    }

    [Serializable]
    public class DataCollect
    {
        // 没有接入账号系统之前，先用UUID替代UID(User Id)
        public string UID { get; set; }
        public string Prompt { get; set; }
        public string Operate { get; set; }
        public List<int> FurnIntList { get; set; }
        public List<string> FurnCatList { get; set; }
        public Room Layout;
    }
}