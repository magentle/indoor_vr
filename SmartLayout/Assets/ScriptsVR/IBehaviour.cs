namespace ScriptsVR
{
    public interface IBehaviour
    {
        void Enable();
        void Awake();
        void Start();
        void Update();
        void LateUpdate();
        void FixedUpdate();
        void Destroy();
    }

    public class Behaviour : IBehaviour
    {
        public AppManager AppManager;

        public Behaviour(AppManager manager)
        {
            AppManager = manager;
        }
        public virtual void Enable() { }
        public virtual void Awake() { }

        public virtual void Start() { }

        public virtual void Update() { }

        public virtual void LateUpdate() { }

        public virtual void FixedUpdate() { }

        public virtual void Destroy() { }
    }
}
