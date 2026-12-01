using System;
using System.Runtime.InteropServices;
using UnityEngine;
#if UNITY_EDITOR

public class GlobalDragManager : MonoBehaviour
{
    public GameObject draggedObject;
    public GameObject selectedObject = null;
    public Vector3 screenPoint;
    public Vector3 offset;
    public Vector3 position;
    public float objOffset;

    public Bounds dragsBounds;
    public Camera camera;
    public Camera topViewCamera;

    private Material lineMaterial;
    private Bounds _selectObjectsBound;

    // 发送到React
    [DllImport("__Internal")]
    private static extern void SyncPosition(string x, string y, string z);

    public void Start()
    {
    }

    void Update()
    {
        //点击物体发出射线
        if (Input.GetMouseButtonDown(0))
        {
            RaycastHit hit;
            Ray ray = topViewCamera.ScreenPointToRay(Input.mousePosition);

            if (Physics.Raycast(ray, out hit, Mathf.Infinity, ~(1 << LayerMask.NameToLayer("Immovable"))))
            {
                //获取物体
                draggedObject = hit.collider.gameObject;

                dragsBounds = draggedObject.GetComponent<BoxCollider>().bounds;
                // 先把物体的碰撞盒关掉，防止Physics.CheckBox检测到自己
                draggedObject.GetComponent<BoxCollider>().enabled = false;

                selectedObject = hit.collider.gameObject;
                //计算鼠标与物体偏移值
                screenPoint =
                    topViewCamera.WorldToScreenPoint(draggedObject.transform.position);
                offset = draggedObject.transform.position -
                    topViewCamera.ScreenToWorldPoint(new Vector3(Input.mousePosition.x,
                        Input.mousePosition.y,
                        screenPoint.z));


                var line = selectedObject.GetComponent<BoxColliderGizmo>();
                Debug.Log(selectedObject.name);
                if (line && line.enabled == false)
                {
                    line.enabled = true;
                }
            }
        }

        if (selectedObject != null)
        {
            if (Input.GetKey(KeyCode.Backspace))
            {
                GameObject.Destroy(draggedObject);
                draggedObject = null;
                selectedObject = null;

                return;

            }
        }

        if (Input.GetMouseButton(0) && draggedObject != null)
        {
            Vector3 curScreenPoint = new Vector3(Input.mousePosition.x, Input.mousePosition.y, screenPoint.z);
            Vector3 curPosition = topViewCamera.ScreenToWorldPoint(curScreenPoint) + offset;
            //禁止物体上下移动

            RotateDraggedObject(draggedObject);
            if (curPosition.x > 2.5 || curPosition.x < -2.5 || curPosition.z > 2.5 || curPosition.z < -2.5)
            {
                return;
            }

            // 碰撞检测
            var isColliding = Physics.CheckBox(curPosition, dragsBounds.extents);
            if (isColliding)
            {
                // Debug.Log("Colliding");                
            }
            else
            {
                curPosition.y = draggedObject.transform.position.y;
                draggedObject.transform.position = curPosition;
                position = selectedObject.transform.localPosition;


#if !UNITY_EDITOR
                SyncPosition(curPosition.x.ToString(), curPosition.y.ToString(), curPosition.z.ToString());
#endif
            }
        }

        //松开鼠标
        if (Input.GetMouseButtonUp(0) && selectedObject != null && draggedObject != null)
        {
            draggedObject.GetComponent<BoxCollider>().enabled = true;

            selectedObject.GetComponent<BoxColliderGizmo>().enabled = false;

            draggedObject = null;
            dragsBounds = new Bounds();
            position = selectedObject.transform.localPosition;

            selectedObject = null;

            // _selectObjectsBound = null;

            // if (selectedObject != null && position != selectedObject.transform.localPosition)
            // {
            //     Debug.Log("selectedObject is exit");
            //     //selectedObject.GetComponent<Rigidbody>().transform.position = position;
            //     position.y = selectedObject.transform.position.y;
            //     selectedObject.transform.localPosition = position;
            // }
        }
    }

    public void RotateDraggedObject(GameObject target)
    {
        float angle = 60;
        Vector3 axis = Vector3.zero;

        if (Input.GetKey(KeyCode.Q))
        {
            axis = Vector3.down;
        }
        else if (Input.GetKey(KeyCode.E))
        {
            axis = Vector3.up;
        }
        else return;

        target.transform.Rotate(axis, angle * Time.deltaTime);
    }

    public void setObjOffset(float value)
    {
        objOffset = value;
    }

    public void ObjXPosP()
    {
        position = new Vector3(position.x + objOffset, position.y, position.z);
    }

    public void ObjYPosP()
    {
        position = new Vector3(position.x, position.y, position.z + objOffset);
    }

    public void ObjXPosM()
    {
        position = new Vector3(position.x - objOffset, position.y, position.z);
    }

    public void ObjYPosM()
    {
        position = new Vector3(position.x, position.y, position.z - objOffset);
    }
}

#endif
