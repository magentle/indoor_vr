namespace RoomDTO.ObjReader
{
    using System.Collections;
    using System.Collections.Generic;
    using UnityEngine;
 
    /// <summary>
    /// 完整模型=网格+材质
    /// </summary>
    public class ObjModel 
    {
        public List<ObjPart> objParts;   //网格
        public List<ObjMatItem> ObjMats; //材质
    }
}