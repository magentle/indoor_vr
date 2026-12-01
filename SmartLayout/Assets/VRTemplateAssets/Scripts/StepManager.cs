using System;
using System.Collections.Generic;
using TMPro;
using UnityEngine;

namespace Unity.VRTemplate
{
    /// <summary>
    /// Controls the steps in the in coaching card.
    /// </summary>
    public class StepManager : MonoBehaviour
    {
        [Serializable]
        class Step
        {
            [SerializeField]
            public GameObject stepObject;

            [SerializeField]
            public string buttonText;
        }

        [SerializeField]
        public TextMeshProUGUI m_StepButtonTextField;

        [SerializeField]
        List<Step> m_StepList = new List<Step>();

        int m_CurrentStepIndex = 0;

        public void Next()
        {
            if (m_StepList == null || m_StepList.Count == 0)
                return;

            // 禁用当前步骤
            if (m_CurrentStepIndex < m_StepList.Count && m_StepList[m_CurrentStepIndex]?.stepObject != null)
                m_StepList[m_CurrentStepIndex].stepObject.SetActive(false);

            m_CurrentStepIndex = (m_CurrentStepIndex + 1) % m_StepList.Count;

            // 启用下一步
            if (m_CurrentStepIndex < m_StepList.Count && m_StepList[m_CurrentStepIndex]?.stepObject != null)
            {
                m_StepList[m_CurrentStepIndex].stepObject.SetActive(true);
                m_StepButtonTextField.text = m_StepList[m_CurrentStepIndex].buttonText;
            }
        }
    }
}
