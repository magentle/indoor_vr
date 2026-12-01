using UnityEditor;
using UnityEngine;
namespace ScriptsVR.Editor
{
    [CustomEditor(typeof(AppDataSO))]
    public class AppDataSOEditor : UnityEditor.Editor
    {
        public override void OnInspectorGUI()
        {
            // 1. 获取当前正在绘制的AppDataSO对象的SerializedObject表示
            // 这是所有操作的基础，它提供了对序列化数据的访问和Undo支持
            SerializedObject so = serializedObject;

            // 2. 获取迭代器，用于遍历所有可序列化的字段
            SerializedProperty iterator = so.GetIterator();
            bool enterChildren = true; // 控制是否深入嵌套结构或类

            // 3. 开始迭代所有属性
            while (iterator.NextVisible(enterChildren))
            {
                enterChildren = false; // 只在第一次迭代时进入子级

                // 跳过不需要绘制的内置属性
                // "m_Script" 是Unity用于引用脚本本身的内置属性，我们通常不希望用户修改它
                if (iterator.name == "m_Script")
                {
                    // 但我们仍然显示它，设置为只读，以便用户知道使用的是哪个脚本
                    GUI.enabled = false; // 禁用GUI交互
                    EditorGUILayout.PropertyField(iterator, true);
                    GUI.enabled = true; // 恢复GUI交互
                    continue;
                }

                // 4. 为每个属性绘制对应的字段
                // 第二个参数为true表示绘制嵌套的子属性
                EditorGUILayout.PropertyField(iterator, true);
            }

            // 5. 将所有挂起的修改应用回目标对象
            // 这是关键一步，确保在Inspector中的编辑会实际保存到资产中
            so.ApplyModifiedProperties();
        }
    }
}
