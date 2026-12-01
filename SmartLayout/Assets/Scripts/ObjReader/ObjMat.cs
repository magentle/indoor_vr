using System.Collections;
using System.Collections.Generic;
using UnityEngine;

namespace RoomDTO.ObjReader
{
//mtl数据结构（记录的是材质对应的贴图）
    public class ObjMatItem
    {
        /// <summary>
        /// 材质名称
        /// </summary>
        public string strMatName;

        public int illum;
        public Vector3 Kd;
        public Vector3 Ka;
        public Vector3 Tf;
        public Vector2 widthHeight;
        public string map_Kd;
        public float Ni;

        public ObjMatItem()
        {
            strMatName = "";
            illum = -1;
            Kd = new Vector3(0.0f, 0.0f, 0.0f);
            Ka = new Vector3(0.0f, 0.0f, 0.0f);
            Tf = new Vector3(0.0f, 0.0f, 0.0f);
            map_Kd = "";
            Ni = 1.0f;
            widthHeight.x = 0.0f;
            widthHeight.y = 0.0f;
        }
    }
}