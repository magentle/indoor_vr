using System;
using System.Collections;
using System.Collections.Generic;
using ScriptsVR;
using UnityEngine;
using Object = UnityEngine.Object;

namespace ScriptsVR
{
    public class AppManager : MonoBehaviour
    {
        private List<IBehaviour> behaviours = new List<IBehaviour>();
        private Dictionary<Type, int> behaviourIndexMap = new Dictionary<Type, int>();
        public AppDataSO appData;
        
        // 在这里注册所有的Behaviour脚本
        public void RegisterBehaviour()
        {
            Register<HelloWorld>();

            // 手动注册
            // Register<HelloWorld>(new HelloWorld(appData));

            
        }
        
        // 获取某个脚本
        // e.g GetBehaviour<HelloWorld>();
        public T GetBehaviour<T>() where T : Behaviour
        {
            if (behaviourIndexMap.TryGetValue(typeof(T), out int index))
            {
                return behaviours[index] as T;
            }
            return null;
        }

        void Register<T>() where T : Behaviour
        {
            object[] parameters = new object[]
            {
                this
            };
            behaviours.Add((T)Activator.CreateInstance(typeof(T), parameters));
            behaviourIndexMap[typeof(T)] = behaviours.Count - 1;
        }

        void Register<T>(T t) where T : Behaviour
        {
            behaviours.Add(t);
            behaviourIndexMap[typeof(T)] = behaviours.Count - 1;
        }

        #region MonoBehaviour LifeCycle

        public void OnEnable()
        {
            RegisterBehaviour();

            foreach (var behaviour in behaviours)
            {
                behaviour.Enable();
            }
        }

        public void Awake()
        {
            foreach (var behaviour in behaviours)
            {
                behaviour.Awake();
            }
        }
        void Start()
        {
            foreach (var behaviour in behaviours)
            {
                behaviour.Start();
            }
        }

        // Update is called once per frame
        void Update()
        {
            foreach (var behaviour in behaviours)
            {
                behaviour.Update();
            }
        }

        void LateUpdate()
        {
            foreach (var behaviour in behaviours)
            {
                behaviour.LateUpdate();
            }
        }

        void FixedUpdate()
        {
            foreach (var behaviour in behaviours)
            {
                behaviour.FixedUpdate();
            }

        }
        void OnDestroy()
        {
            foreach (var behaviour in behaviours)
            {
                behaviour.Destroy();
            }
        }

        #endregion


    }

}
