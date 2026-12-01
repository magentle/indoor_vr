using System;
using System.Collections.Generic;

[Serializable]
public class FurnitureListResponse
{
    public List<FurnitureData> data;
    public int total;
    public int page;
    public int page_size;
}

[Serializable]
public class FurnitureData
{
    public string model_id;
    public string image;
    public string server_url;
    public CategoryInfo category;
}

[Serializable]
public class CategoryInfo
{
    public string category;
    public string material;
    public string model_id;
    public string style;
    public string super_category;
    public string theme;
}

[Serializable]
public class UserPreference
{
    public string lastStyle = "";
    public string lastCategory = "";
    public string lastMaterial = "";
    public Dictionary<string, int> styleCount = new Dictionary<string, int>();
    public Dictionary<string, int> categoryCount = new Dictionary<string, int>();
    public Dictionary<string, int> materialCount = new Dictionary<string, int>();
    public List<string> favoriteCombinations = new List<string>();
}
