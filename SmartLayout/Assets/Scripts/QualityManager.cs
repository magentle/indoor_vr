using UnityEngine;
using UnityEngine.Rendering;

public class QualityManager : MonoBehaviour
{
    public enum Tier { Low, Mid, High }
    public Tier currentTier = Tier.High;
    public float targetFpsLow = 45f;
    public float targetFpsMid = 60f;
    public float targetFpsHigh = 90f;
    public float checkInterval = 2f;
    public float dynamicResMin = 0.6f, dynamicResMax = 1.0f;

    private float timer;
    private int sampleFrames;
    private float cooldown;
    void Awake()
    {
#if UNITY_WEBGL || UNITY_ANDROID || UNITY_IOS
        currentTier = Tier.Mid;        // Preserve nearby shadows on Quest.
#elif UNITY_STANDALONE
        // 简单按分辨率 / 显卡粗分：可以直接写 High / Mid，也可以自己写检测逻辑
        if (SystemInfo.graphicsMemorySize >= 4096)
            currentTier = Tier.High;   // 高端 PC / VR 主机
        else
            currentTier = Tier.Mid;    // 普通 PC
#else
        currentTier = Tier.Mid;
#endif
    }

    void Start()
    {
        ApplyTier(currentTier); // 使用之前写好的 ApplyTier
    }
    void Update()
    {
        timer += Time.unscaledDeltaTime;
        sampleFrames++;
        cooldown -= Time.unscaledDeltaTime;
        if (timer >= checkInterval)
        {
            float fps = sampleFrames / Mathf.Max(timer, .001f);
            timer = 0f; sampleFrames = 0;
            if (cooldown <= 0) AutoAdjust(fps);
        }
    }

    void AutoAdjust(float fps)
    {
        if (currentTier == Tier.High && fps < targetFpsHigh * 0.9f) ApplyTier(Tier.Mid);
        else if (currentTier == Tier.Mid && fps < targetFpsMid * 0.9f) ApplyTier(Tier.Low);
        else if (currentTier == Tier.Low && fps > targetFpsMid * 1.05f) ApplyTier(Tier.Mid);
        else if (currentTier == Tier.Mid && fps > targetFpsHigh * 1.05f && !Application.isMobilePlatform) ApplyTier(Tier.High);
    }

    public void ApplyTier(Tier tier)
    {
        currentTier = tier;
        cooldown = 15f;
        switch (tier)
        {
            case Tier.High:
                QualitySettings.SetQualityLevel(2, true);
                ScalableBufferManager.ResizeBuffers(1f, 1f);
                QualitySettings.shadowDistance = Application.isMobilePlatform ? 12f : 25f;
                Shader.globalMaximumLOD = 1000;
                break;
            case Tier.Mid:
                QualitySettings.SetQualityLevel(1, true);
                ScalableBufferManager.ResizeBuffers(1f, 1f);
                QualitySettings.shadowDistance = Application.isMobilePlatform ? 12f : 25f;
                Shader.globalMaximumLOD = 600;
                break;
            case Tier.Low:
                QualitySettings.SetQualityLevel(0, true);
                ScalableBufferManager.ResizeBuffers(1f, 1f);
                QualitySettings.shadowDistance = 10;
                Shader.globalMaximumLOD = 400;
                break;
        }
    }
}
