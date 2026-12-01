using System;
using UnityEditor;
namespace ScriptsVR.Editor
{
    [CustomEditor(typeof(AppManager))]
    public class AppManagerEditor : UnityEditor.Editor
    {
        // 用于缓存AppDataSO的Editor实例，避免重复创建
        private UnityEditor.Editor _appDataEditor;

        public override void OnInspectorGUI()
        {
            // 获取当前正在检查的AppManager实例
            AppManager appManager = (AppManager)target;

            EnsureEditorExists(appManager.appData);

            // 1. 绘制默认的Inspector（显示behaviours列表等字段）
            DrawDefaultInspector();

            EditorGUILayout.Space(10);

            // 2. 绘制一个标题
            EditorGUILayout.LabelField("App Data Configuration", EditorStyles.boldLabel);

            // 3. 绘制AppDataSO的引用字段（方便用户拖拽赋值）
            // appManager.appData = (AppDataSO)EditorGUILayout.ObjectField("App Data SO", appManager.appData, typeof(AppDataSO), false);

            EditorGUILayout.Space(5);

            // 4. 如果appData已赋值，则绘制其详细内容
            if (appManager.appData != null)
            {
                // 确保有Editor实例
                // EnsureEditorExists(appManager.appData);

                // 在折叠区域中绘制AppDataSO的完整内容
                EditorGUILayout.BeginVertical(EditorStyles.helpBox);
                _appDataEditor.OnInspectorGUI();
                EditorGUILayout.EndVertical();
            }
            else
            {
                EditorGUILayout.HelpBox("Please assign an AppDataSO asset.", MessageType.Info);
            }
        }
        // 确保存在AppDataSO的Editor实例
        private void EnsureEditorExists(AppDataSO appData)
        {
            if (_appDataEditor == null)
            {
                _appDataEditor = CreateEditor(appData);
            }
            else if (_appDataEditor.target != appData)
            {
                // 如果目标改变了，重新创建Editor
                DestroyImmediate(_appDataEditor);
                _appDataEditor = CreateEditor(appData);
            }
        }
        // 清理资源，防止内存泄漏
        private void OnDisable()
        {
            if (_appDataEditor != null)
            {
                DestroyImmediate(_appDataEditor);
            }
        }
    }
}
