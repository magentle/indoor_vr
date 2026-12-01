using System;
using UnityEngine;
using UnityEngine.UI;
using Cysharp.Threading.Tasks;

public class ProgressBarManager : MonoBehaviour
{
    public static ProgressBarManager Singleton { get; private set; }

    public Slider progressBar; // 在Unity编辑器中赋值
    public Canvas progressCanvas;
    public float progress = 0f;

    private void Awake()
    {
        Singleton = this;
    }

    public void EnableProgressBar(bool enable)
    {
        if (enable) progressBar.value = 0;
        progressCanvas.enabled = enable;
		progressBar.gameObject.SetActive(enable);
    }
}

public class LayoutProgress
{
    private float _progress = 0;
    private float _updateIncrement = 0.1f;

    public LayoutProgress(float increment)
    {
        _progress = 0;
        _updateIncrement = increment;
    }

    public void UpdateProgress()
    {
        _progress += _updateIncrement;
        ProgressBarManager.Singleton.progressBar.value = _progress;
    }
}