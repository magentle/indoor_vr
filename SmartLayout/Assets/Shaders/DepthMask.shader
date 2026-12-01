Shader "Custom/DepthMask"
{
    SubShader
    {
        Tags { "RenderType"="Opaque" "Queue"="Geometry-1" "RenderPipeline" = "UniversalPipeline" }
        Pass
        {
            ColorMask 0
            ZWrite On
            Cull Front
        }
    }
}
