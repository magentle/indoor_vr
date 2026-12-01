using System;

[Serializable]
public class FurnitureProperties
{
    public bool gravity = true;
    public bool upright = true;
    public bool lightEnabled = false;
    public string attachment = "free";
    public string wallSide = "xMin";
    public FurnitureProperties Copy() => (FurnitureProperties)MemberwiseClone();
}
