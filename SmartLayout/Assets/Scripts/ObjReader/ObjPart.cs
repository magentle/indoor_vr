using System.Collections;
using System.Collections.Generic;
using UnityEngine;

namespace RoomDTO.ObjReader
{
    public class ObjPart
    {
        /// <summary>
        /// 材质名称
        /// </summary>
        public string strMatName;


        /// <summary>
        /// UV坐标数组
        /// </summary>
        public List<Vector2> listUV; //vt

        /// <summary>
        /// 法线数组
        /// </summary>
        public List<Vector3> listNormal; //vn

        /// <summary>
        /// 切线数组
        /// </summary>
        public List<Vector4> listTangent;

        /// <summary>
        /// 顶点数组
        /// </summary>
        public List<Vector3> listVertex; //v

        /// <summary>
        /// 面数组 面索引
        /// </summary>
        public List<int> listTriangle;

        public ObjPart()
        {
            strMatName = "";
            listUV = new List<Vector2>();
            listNormal = new List<Vector3>();
            listVertex = new List<Vector3>();
            listTriangle = new List<int>();
            listTangent = new List<Vector4>();
        }
    }
}