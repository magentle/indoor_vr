using UnityEngine;
using UnityEngine.UI;
using TMPro;
using System.Collections.Generic;

public class TripleInfiniteScrollPanel : MonoBehaviour
{
    [Header("主无限滚动视图")]
    public InfiniteCrollView mainFurnitureScrollView;
    public GameObject mainpanel;

    [Header("三栏无限滚动列表")]
    public InfiniteCrollView categoryScrollView;    // 同分类栏
    public InfiniteCrollView styleScrollView;        // 同风格栏
    public InfiniteCrollView materialScrollView;     // 同材质栏


    public List<FurnitureData> allFurnitureData = new List<FurnitureData>();

    /// <summary>
    /// 显示三栏推荐
    /// </summary>
    public void ShowRecommendations(FurnitureData selectedFurniture,
        List<FurnitureData> categoryItems,
        List<FurnitureData> styleItems,
        List<FurnitureData> materialItems)
    {
        // 激活面板
        gameObject.SetActive(true);

        // 初始化各栏目的无限滚动列表
        InitializeScrollViews(categoryItems, styleItems, materialItems);
    }

    /// <summary>
    /// 初始化三个无限滚动列表
    /// </summary>
    private void InitializeScrollViews(List<FurnitureData> categoryItems,
        List<FurnitureData> styleItems,
        List<FurnitureData> materialItems)
    {
        // 同分类栏
        if (categoryScrollView != null)
        {
            categoryScrollView.gameObject.SetActive(true);
            if (categoryScrollView.allFurnitureData.Count == 0)
            {
                categoryScrollView.allFurnitureData = allFurnitureData;
            }
            categoryScrollView.InitFurnitureList(categoryItems);
        }

        // 同风格栏
        if (styleScrollView != null)
        {
            styleScrollView.gameObject.SetActive(true);
            if (styleScrollView.allFurnitureData.Count == 0)
            {
                styleScrollView.allFurnitureData = allFurnitureData;
            }
            styleScrollView.InitFurnitureList(styleItems);
        }

        // 同材质栏
        if (materialScrollView != null)
        {
            materialScrollView.gameObject.SetActive(true);
            if (materialScrollView.allFurnitureData.Count == 0)
            {
                materialScrollView.allFurnitureData = allFurnitureData;
            }
            materialScrollView.InitFurnitureList(materialItems);
        }
    }

}