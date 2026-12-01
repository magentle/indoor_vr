using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>Physical signage: depth-tested glyphs on a surface, never an overlay.</summary>
public sealed class LobbyPresentation : MonoBehaviour
{
    private readonly Dictionary<Font, Material> fontMaterials = new Dictionary<Font, Material>();
    private Material boardMaterial;

    private void Start()
    {
        PrototypeRoomEnvironment.ConfigureLobbyLighting(gameObject);
        var shader = Resources.Load<Shader>("SmartLayout/WorldTextDepth");
        if (shader == null) { Debug.LogError("[Lobby] WorldTextDepth shader missing"); return; }
        boardMaterial = new Material(Shader.Find("Universal Render Pipeline/Unlit"));
        boardMaterial.color = new Color(.065f, .12f, .15f);
        foreach (var label in GetComponentsInChildren<TextMesh>(true))
        {
            if (label.font == null) continue;
            if (!fontMaterials.TryGetValue(label.font, out var material))
            {
                material = new Material(shader) { mainTexture = label.font.material.mainTexture };
                fontMaterials.Add(label.font, material);
            }
            var renderer = label.GetComponent<MeshRenderer>();
            renderer.sharedMaterial = material;
            renderer.sortingOrder = 0;
            renderer.shadowCastingMode = ShadowCastingMode.Off;
            renderer.receiveShadows = false;
            // The primary wall has a front face at z=5.795. Keep glyphs 8 mm in front.
            if (label.transform.parent == transform && label.transform.localPosition.z > 5.6f)
            {
                var p = label.transform.localPosition; p.z = 5.787f; label.transform.localPosition = p;
                Fit(label, 5.7f, label.text == "SMARTLAYOUT" ? .42f : .24f);
            }
            if (label.text.StartsWith("01 /"))
            {
                Fit(label, 2.35f, .22f);
                Board(label.transform.parent, label.transform.localPosition + Vector3.forward * .032f,
                    new Vector3(2.6f, .38f, .04f), "Explore sign backing");
                var p = label.transform.localPosition;
                Board(label.transform.parent, new Vector3(p.x, p.y * .5f, p.z + .07f),
                    new Vector3(.055f, Mathf.Max(.1f, p.y), .055f), "Explore sign support");
                label.color = Color.white;
            }
            if (label.text.StartsWith("02 /") || label.text.StartsWith("Web 与 VR"))
            {
                var p = label.transform.localPosition; p.z = 5.60f; label.transform.localPosition = p;
                Fit(label, 2.9f, label.text.StartsWith("02 /") ? .25f : .16f);
                label.color = Color.white;
            }
        }
        Board(transform, new Vector3(3.8f, 2.58f, 5.64f), new Vector3(3.2f, .95f, .05f), "Collaboration wall sign");
        Font.textureRebuilt += RefreshFont;
    }

    private void RefreshFont(Font font)
    {
        if (font != null && fontMaterials.TryGetValue(font, out var material))
            material.mainTexture = font.material.mainTexture;
    }

    private static void Fit(TextMesh text, float width, float height)
    {
        text.font.RequestCharactersInTexture(text.text, text.fontSize, text.fontStyle);
        float row = 0, longest = 0; int lines = 1;
        foreach (char c in text.text)
        {
            if (c == '\n') { longest = Mathf.Max(longest, row); row = 0; lines++; }
            else if (text.font.GetCharacterInfo(c, out var glyph, text.fontSize, text.fontStyle)) row += glyph.advance;
        }
        longest = Mathf.Max(longest, row);
        // TextMesh uses characterSize / 10 world units per font pixel.
        text.characterSize = Mathf.Min(text.characterSize, 10f * Mathf.Min(width / Mathf.Max(1, longest), height / (text.fontSize * lines)));
    }

    private void Board(Transform parent, Vector3 position, Vector3 size, string title)
    {
        var board = GameObject.CreatePrimitive(PrimitiveType.Cube);
        board.name = title; board.transform.SetParent(parent, false);
        board.transform.localPosition = position; board.transform.localScale = size;
        board.GetComponent<Renderer>().sharedMaterial = boardMaterial;
        var collider = board.GetComponent<Collider>(); collider.enabled = false; Destroy(collider);
    }

    private void OnDestroy()
    {
        Font.textureRebuilt -= RefreshFont;
        foreach (var material in fontMaterials.Values) if (material != null) Destroy(material);
        if (boardMaterial != null) Destroy(boardMaterial);
    }
}
