using System;
using System.Collections;
using System.Collections.Generic;
using TMPro;
using UnityEngine;

public class TextManager : MonoBehaviour
{
    public static TextManager Singleton;
    public TextMeshPro tmpPrefab;

    [SerializeField] private Stack<TextMeshPro> _pool = new Stack<TextMeshPro>();

    public int currentStackNumber;


    public void Awake()
    {
        Singleton = this;
    }

    public void FixedUpdate()
    {
        currentStackNumber = _pool.Count;
    }

    public TextMeshPro GetTMP()
    {
        if (_pool.Count > 0)
        {
            var tmp = _pool.Pop();
            tmp.gameObject.SetActive(true);
            return tmp;
        }
        else
        {
            var tmp = Instantiate(tmpPrefab);
            tmp.transform.parent = transform;
            return tmp;
        }
    }

    public void ReturnTMP(TextMeshPro tmp)
    {
        tmp.gameObject.SetActive(false);
        _pool.Push(tmp);
    }
}