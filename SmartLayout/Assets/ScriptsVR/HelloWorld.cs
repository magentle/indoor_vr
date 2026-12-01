using System.Collections;
using System.Collections.Generic;
using ScriptsVR;
using UnityEngine;
using Behaviour = ScriptsVR.Behaviour;

namespace ScriptsVR
{
    public class HelloWorld : Behaviour
    {
        public HelloWorld(AppManager appManager) : base(appManager)
        {
        }
        
        public override void Start()
        {
            Debug.Log("hello world " + AppManager.appData.playerName);
        }

        public override void Update()
        {

        }

    }
}
