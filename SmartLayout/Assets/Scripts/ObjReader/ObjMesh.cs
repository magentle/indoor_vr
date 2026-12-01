using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace RoomDTO.ObjReader
{
    /// <summary>
    /// 负责从.obj文件中加载数据
    /// </summary>
    public class ObjMesh
    {
        /// <summary>
        /// UV坐标列表
        /// </summary>
        private List<Vector3> uvArrayList;

        /// <summary>
        /// 法线列表
        /// </summary>
        private List<Vector3> normalArrayList;

        /// <summary>
        /// 顶点列表
        /// </summary>
        private List<Vector3> vertexArrayList;

        public List<ObjPart> listObjParts;
        public List<ObjMatItem> listObjMats;

        public string _strMatPath { get; set; }
        public string _strObjPath { get; set; }
        public string _strObjName { get; set; }

        /// <summary>
        /// 构造函数    
        /// </summary>
        public ObjMesh()
        {
            //初始化列表
            uvArrayList = new List<Vector3>();
            normalArrayList = new List<Vector3>();
            vertexArrayList = new List<Vector3>();

            listObjParts = new List<ObjPart>();
            listObjMats = new List<ObjMatItem>();
            _strMatPath = _strObjName = "";
        }


        /// <summary>
        /// 从一个文本化后的.obj文件中加载模型
        /// </summary>
        public ObjMesh LoadFromObj(string strObjPath)
        {
            _strObjPath = strObjPath;
            _strObjName = strObjPath;
            _strObjName = _strObjName.Replace("/", "");

            //读取内容
            if (!File.Exists(strObjPath))
            {
                Debug.Log("file not exists");
                return null;
            }


            StreamReader reader = new StreamReader(strObjPath, System.Text.Encoding.Default);
            string objText = reader.ReadToEnd();
            reader.Close();
            if (objText.Length <= 0)
                return null;

            //v这一行在3dsMax中导出的.obj文件
            //  前面是两个空格后面是一个空格
            objText = objText.Replace("  ", " ");

            //将文本化后的obj文件内容按行分割
            string[] allLines = objText.Split('\n');
            foreach (string line in allLines)
            {
                //将每一行按空格分割
                char[] charsToTrim = { ' ' };
                string[] chars = line.TrimEnd('\r').TrimStart(' ')
                    .Split(charsToTrim, StringSplitOptions.RemoveEmptyEntries);
                if (chars.Length <= 0)
                {
                    continue;
                }

                //根据第一个字符来判断数据的类型
                switch (chars[0])
                {
                    case "mtllib":
                        _strMatPath = _strObjPath.Substring(0, _strObjPath.LastIndexOf('/') + 1) + chars[1];
                        break;
                    case "v":
                        //处理顶点
                        this.vertexArrayList.Add(new Vector3(
                            -(ConvertToFloat(chars[1])),
                            ConvertToFloat(chars[2]),
                            ConvertToFloat(chars[3]))
                        );
                        break;
                    case "vn":
                        //处理法线
                        this.normalArrayList.Add(new Vector3(
                            -ConvertToFloat(chars[1]),
                            ConvertToFloat(chars[2]),
                            ConvertToFloat(chars[3]))
                        );
                        break;
                    case "vt":
                        //处理UV
                        this.uvArrayList.Add(new Vector3(
                            ConvertToFloat(chars[1]),
                            ConvertToFloat(chars[2]))
                        );
                        break;
                    case "usemtl":
                        ObjPart objPart = new ObjPart();
                        objPart.strMatName = chars[1]; //材质名称
                        listObjParts.Add(objPart);
                        break;
                    case "f":
                        //处理面
                        GetTriangleList(chars);
                        break;
                }
            }

            //获取mtl文件路径
            // string mtlFilePath = strObjPath.Replace(".obj", ".mtl");
            if (_strMatPath != "")
            {
                listObjMats = LoadFormMtl(_strMatPath);
            }

            return this;
        }

        public ObjMesh LoadFromObj(string objText, string mtlText)
        {
            if (objText.Length <= 0)
                return null;

            //v这一行在3dsMax中导出的.obj文件
            //  前面是两个空格后面是一个空格
            objText = objText.Replace("  ", " ");

            //将文本化后的obj文件内容按行分割
            string[] allLines = objText.Split('\n');
            foreach (string line in allLines)
            {
                //将每一行按空格分割
                char[] charsToTrim = { ' ' };
                string[] chars = line.TrimEnd('\r').TrimStart(' ')
                    .Split(charsToTrim, StringSplitOptions.RemoveEmptyEntries);
                if (chars.Length <= 0)
                {
                    continue;
                }

                //根据第一个字符来判断数据的类型
                switch (chars[0])
                {
                    case "mtllib":
                        _strMatPath = "model.mtl";
                        break;
                    case "v":
                        //处理顶点
                        this.vertexArrayList.Add(new Vector3(
                            -(ConvertToFloat(chars[1])),
                            ConvertToFloat(chars[2]),
                            ConvertToFloat(chars[3]))
                        );
                        break;
                    case "vn":
                        //处理法线
                        this.normalArrayList.Add(new Vector3(
                            -ConvertToFloat(chars[1]),
                            ConvertToFloat(chars[2]),
                            ConvertToFloat(chars[3]))
                        );
                        break;
                    case "vt":
                        //处理UV
                        this.uvArrayList.Add(new Vector3(
                            ConvertToFloat(chars[1]),
                            ConvertToFloat(chars[2]))
                        );
                        break;
                    case "usemtl":
                        ObjPart objPart = new ObjPart();
                        objPart.strMatName = chars[1]; //材质名称
                        listObjParts.Add(objPart);
                        break;
                    case "f":
                        //处理面
                        GetTriangleList(chars);
                        break;
                }
            }

            listObjMats = LoadFormMtlText(mtlText);

            return this;
        }

        /// <summary>
        /// 获取面列表.
        /// </summary>
        /// <param name="chars">Chars.</param>
        /// 
        private List<Vector3> indexVectorList = new List<Vector3>();

        private Vector3 indexVector = new Vector3(0, 0);

        private void GetTriangleList(string[] chars)
        {
            // 确保至少有一个ObjPart，防止face出现在usemtl之前
            if (listObjParts.Count == 0)
            {
                ObjPart defaultPart = new ObjPart();
                defaultPart.strMatName = "default";
                listObjParts.Add(defaultPart);
            }

            indexVectorList.Clear();
            for (int i = 1; i < chars.Length; ++i)
            {
                //将每一行按照空格分割后从第一个元素开始
                //按照/继续分割可依次获得顶点索引、法线索引和UV索引
                string[] indexs = chars[i].Split('/');
                Vector3 vertex = (Vector3)vertexArrayList[ConvertToInt(indexs[0]) - 1];
                listObjParts[listObjParts.Count - 1].listVertex.Add(vertex);

                indexVector = new Vector3(0, 0);
                //UV索引
                if (indexs.Length > 1)
                {
                    if (indexs[1] != "")
                        indexVector.y = ConvertToInt(indexs[1]);
                }

                //法线索引
                if (indexs.Length > 2)
                {
                    if (indexs[2] != "")
                        indexVector.z = ConvertToInt(indexs[2]);
                }

                //给UV数组赋值
                if (uvArrayList.Count > 0 && indexVector.y > 0.01)
                {
                    Vector3 tVec = (Vector3)uvArrayList[(int)indexVector.y - 1];
                    listObjParts[listObjParts.Count - 1].listUV.Add(new Vector2(tVec.x, tVec.y));
                }

                //给法线数组赋值
                if (normalArrayList.Count > 0 && indexVector.z > 0.01)
                {
                    Vector3 nVec = (Vector3)normalArrayList[(int)indexVector.z - 1];
                    listObjParts[listObjParts.Count - 1].listNormal.Add(nVec);
                }

                //将索引向量加入列表中
                indexVectorList.Add(indexVector);
            }

            //面索引
            int nCount = listObjParts[listObjParts.Count - 1].listVertex.Count -
                         indexVectorList.Count; //nCount==0 3 6 9 indexVectorList.Count=3 三角形面
            //Debug.Log(indexVectorList.Count);
            for (int j = 1; j < indexVectorList.Count - 1; ++j)
            {
                //按照0,1,2这样的方式来组成面          
                listObjParts[listObjParts.Count - 1].listTriangle.Add(nCount);
                listObjParts[listObjParts.Count - 1].listTriangle.Add(nCount + j);
                listObjParts[listObjParts.Count - 1].listTriangle.Add(nCount + j + 1);
            }
        }

        /// <summary>
        /// 将一个字符串转换为浮点类型
        /// </summary>
        /// <param name="s">待转换的字符串</param>
        /// <returns></returns>
        private float ConvertToFloat(string s)
        {
            //return (float)System.Convert.ToDouble(s,CultureInfo.InvariantCulture);
            float fValue = 0.0f;
            try
            {
                fValue = (float)Convert.ToDouble(s);
            }
            catch (Exception ex)
            {
                Debug.LogError("数据[" + s + "]转换失败! " + ex.Message);
            }

            return fValue;
        }

        /// <summary>
        /// 将一个字符串转化为整型 /// </summary>
        /// <returns>待转换的字符串</returns>
        /// <param name="s"></param>
        private int ConvertToInt(string s)
        {
            //return System.Convert.ToInt32(s, CultureInfo.InvariantCulture);
            int nValue = 0;
            try
            {
                nValue = Convert.ToInt32(s);
            }
            catch (Exception ex)
            {
                Debug.LogError("数据[" + s + "]转换失败! " + ex.Message);
            }

            return nValue;
        }

        public List<ObjMatItem> LoadFormMtl(string strMtlText)
        {
            List<ObjMatItem> listObjMats = new List<ObjMatItem>();
            DirectoryInfo mtlParent = Directory.GetParent(_strObjPath);


            if (!File.Exists(strMtlText)) return null;

            Stream mtlStream = new FileStream(strMtlText, FileMode.Open); //mtl文件与obj文件处于同一级目录下
            StreamReader reader = new StreamReader(mtlStream);
            string mtlText = reader.ReadToEnd();
            reader.Close();
            if (mtlText == "")
                return listObjMats;

            //将文本化后的内容按行分割
            string[] allLines = mtlText.Split('\n');
            foreach (string line in allLines)
            {
                //按照空格分割每一行的内容
                string[] chars = line.TrimEnd('\r').TrimStart(' ').Split(' ');
                switch (chars[0])
                {
                    case "newmtl":
                        //处理材质名
                        ObjMatItem matItem = new ObjMatItem();
                        matItem.strMatName = chars[1];
                        listObjMats.Add(matItem);
                        //根据贴图创建材质球
                        break;
                    case "Ka":
                        listObjMats[listObjMats.Count - 1].Ka = new Vector3(
                            ConvertToFloat(chars[1]),
                            ConvertToFloat(chars[2]),
                            ConvertToFloat(chars[3])
                        );
                        break;
                    case "Kd":
                        //处理漫反射
                        listObjMats[listObjMats.Count - 1].Kd = new Vector3(
                            ConvertToFloat(chars[1]),
                            ConvertToFloat(chars[2]),
                            ConvertToFloat(chars[3])
                        );
                        break;
                    case "Ks":
                        //暂时仅考虑漫反射
                        break;
                    case "Ke":
                        //Todo
                        break;
                    case "Tf":
                        //处理漫反射
                        listObjMats[listObjMats.Count - 1].Tf = new Vector3(
                            ConvertToFloat(chars[1]),
                            ConvertToFloat(chars[2]),
                            ConvertToFloat(chars[3])
                        );
                        break;
                    case "Ni":
                        listObjMats[listObjMats.Count - 1].Ni = ConvertToFloat(chars[1]);
                        break;
                    case "e":
                        //Todo
                        break;
                    case "illum":
                        listObjMats[listObjMats.Count - 1].illum = Convert.ToInt32(chars[1]);
                        break;
                    case "map_Ka":
                        //暂时仅考虑漫反射
                        break;
                    case "map_Kd":
                        //处理漫反射贴图
                        string textureName = chars[1].Substring(chars[1].LastIndexOf("\\") + 1,
                            chars[1].Length - chars[1].LastIndexOf("\\") - 1);
                        listObjMats[listObjMats.Count - 1].map_Kd = textureName;

                        break;
                    case "map_Ks":
                        //暂时仅考虑漫反射
                        break;
                }
            }

            return listObjMats;
        }

        public List<ObjMatItem> LoadFormMtlText(string mtlText)
        {
            if (mtlText == "")
                return listObjMats;

            //将文本化后的内容按行分割
            string[] allLines = mtlText.Split('\n');
            foreach (string line in allLines)
            {
                //按照空格分割每一行的内容
                string[] chars = line.TrimEnd('\r').TrimStart(' ').Split(' ');
                switch (chars[0])
                {
                    case "newmtl":
                        //处理材质名
                        ObjMatItem matItem = new ObjMatItem();
                        matItem.strMatName = chars[1];
                        listObjMats.Add(matItem);
                        //根据贴图创建材质球
                        break;
                    case "Ka":
                        listObjMats[listObjMats.Count - 1].Ka = new Vector3(
                            ConvertToFloat(chars[1]),
                            ConvertToFloat(chars[2]),
                            ConvertToFloat(chars[3])
                        );
                        break;
                    case "Kd":
                        //处理漫反射
                        listObjMats[listObjMats.Count - 1].Kd = new Vector3(
                            ConvertToFloat(chars[1]),
                            ConvertToFloat(chars[2]),
                            ConvertToFloat(chars[3])
                        );
                        break;
                    case "Ks":
                        //暂时仅考虑漫反射
                        break;
                    case "Ke":
                        //Todo
                        break;
                    case "Tf":
                        //处理漫反射
                        listObjMats[listObjMats.Count - 1].Tf = new Vector3(
                            ConvertToFloat(chars[1]),
                            ConvertToFloat(chars[2]),
                            ConvertToFloat(chars[3])
                        );
                        break;
                    case "Ni":
                        listObjMats[listObjMats.Count - 1].Ni = ConvertToFloat(chars[1]);
                        break;
                    case "e":
                        //Todo
                        break;
                    case "illum":
                        listObjMats[listObjMats.Count - 1].illum = Convert.ToInt32(chars[1]);
                        break;
                    case "map_Ka":
                        //暂时仅考虑漫反射
                        break;
                    case "map_Kd":
                        //处理漫反射贴图
                        string textureName = chars[1].Substring(chars[1].LastIndexOf("\\") + 1,
                            chars[1].Length - chars[1].LastIndexOf("\\") - 1);
                        listObjMats[listObjMats.Count - 1].map_Kd = textureName;

                        break;
                    case "map_Ks":
                        //暂时仅考虑漫反射
                        break;
                }
            }

            return listObjMats;
        }
    }
}