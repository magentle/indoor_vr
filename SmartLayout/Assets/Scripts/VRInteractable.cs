using UnityEngine;
using UnityEngine.XR.Interaction.Toolkit;
using UnityEngine.XR.Interaction.Toolkit.Interactables;
using UnityEngine.XR.Interaction.Toolkit.Interactors;

public class VRInteractable : MonoBehaviour
{
    [Header("交互配置")]
    [SerializeField] private bool isGrabbable = true;
    [SerializeField] private XRBaseInteractable interactable;

    [Header("网络同步配置")]
    [SerializeField] private string objectId;
    [SerializeField] private string prefabName = "";
    [SerializeField] private bool isNetworkSpawned = false;

    private Rigidbody rb;
    private bool isBeingDragged = false;
    private bool isNetworkLocked = false;
    private bool keepsHeight = false;
    private Transform grabAnchor;
    private Vector3 grabStartAnchor, grabStartPosition;
    private float grabHeight, nextPlacementCheck;
    private Quaternion grabStartRotation, anchorStartRotation, validRotation;
    private Vector3 validPosition;
    private bool hasValidPlacement;
    private Collider[] physicalColliders;
    private readonly Collider[] overlapBuffer = new Collider[256];
    private readonly RaycastHit[] supportHits = new RaycastHit[128];
    private readonly float[] supportHeights = new float[5];
    private float deleteHeld;
    private bool deletePending;
    private bool deleteArmed;
    private static VRInteractable deleteTarget;
    private Vector3 lastPosition;
    private Quaternion lastRotation;
    private Vector3 lastScale;
    private Vector3 localSize = Vector3.one;

    private float positionThreshold = 0.01f;
    private float rotationThreshold = 0.5f;
    private float updateInterval = 5f; // low-frequency validated checkpoints
    private float nextLease;
    private float lastUpdateTime = 0f;

    private NetworkManager networkManager;

    public string ObjectId => objectId;
    public Transform SelectionHand { get; private set; }
    public bool IsNetworkSpawned => isNetworkSpawned;
    public FurnitureProperties Properties { get; private set; } = new FurnitureProperties();
    public bool CanEditProperties => !isNetworkLocked && !deletePending && !settling;
    private bool settling;
    private bool simpleEditing;
    public bool HasActiveOperation => simpleEditing || isBeingDragged || settling;
    public bool SimpleStep(Vector3 delta, float yaw)
    {
        if (!CanEditProperties) return false;
        if (!simpleEditing)
        {
            grabStartPosition = transform.position; grabStartRotation = transform.rotation;
            simpleEditing = true; FreezePhysics();
            networkManager?.SendDragStart(objectId);
        }
        transform.SetPositionAndRotation(transform.position + delta,
            Quaternion.Euler(0, yaw, 0) * transform.rotation);
        return true;
    }
    public bool FinishSimple(bool cancel)
    {
        if (!simpleEditing) return true;
        if (!cancel && !TryPlacement(transform.position, transform.rotation, out _, out _)) return false;
        simpleEditing = false;
        if (cancel) transform.SetPositionAndRotation(grabStartPosition, grabStartRotation);
        else { CommitReleasedPose(); return true; }
        networkManager?.SendDragEnd(objectId);
        return true;
    }
    public bool IsSettling => settling;
    private int settleGeneration;
    private FurnitureProperties lastSharedProperties = new FurnitureProperties();
    private Bounds modelBounds;
    public void ApplyProperties(FurnitureProperties value) { Properties = value.Copy(); lastSharedProperties = value.Copy(); }

    public bool ChangeProperties(FurnitureProperties value)
    {
        if (!CanEditProperties) return false;
        var before = Properties;
        Properties = value.Copy();
        if (before.gravity == Properties.gravity && before.upright == Properties.upright &&
            before.attachment == Properties.attachment && before.wallSide == Properties.wallSide)
        {
            networkManager?.SendDragStart(objectId);
            SendPositionUpdate();
            if (!HasActiveOperation) networkManager?.SendDragEnd(objectId);
            return true;
        }
        if (Properties.gravity && Properties.attachment == "free")
        {
            networkManager?.SendDragStart(objectId);
            if (!isBeingDragged)
            {
                grabStartPosition = transform.position;
                grabStartRotation = transform.rotation;
                lastPosition = grabStartPosition; lastRotation = grabStartRotation;
                StartCoroutine(SettleAndCommit());
            }
            else if (rb != null) rb.useGravity = true;
            return true; // Publish the properties together with the final rested pose.
        }
        if (!TryPlacement(transform.position, transform.rotation, out var position, out var rotation))
        { Properties = before; return false; }
        networkManager?.SendDragStart(objectId);
        transform.SetPositionAndRotation(position, rotation);
        if (rb != null) rb.useGravity = isBeingDragged && Properties.gravity && Properties.attachment == "free";
        SendPositionUpdate();
        if (!isBeingDragged) networkManager?.SendDragEnd(objectId);
        return true;
    }

    public void DeleteFromPanel()
    {
        if (!CanEditProperties) return;
        deletePending = true;
        FreezePhysics();
        networkManager?.SendModelDelete(objectId);
    }

    private void Awake()
    {
        if (GetComponent<FurnitureLamp>() == null) gameObject.AddComponent<FurnitureLamp>();
        networkManager = NetworkManager.Instance;
        if (networkManager != null) networkManager.OnError += OnNetworkError;

        if (interactable == null)
        {
            interactable = GetComponent<XRBaseInteractable>();
        }

        if (interactable == null && isGrabbable)
        {
            var grabInteractable = gameObject.AddComponent<XRGrabInteractable>();
            grabInteractable.useDynamicAttach = true;
            interactable = grabInteractable;

        }

        SetupRigidbody();
        if (interactable is XRGrabInteractable grab)
        {
            grab.useDynamicAttach = true;
            grab.selectMode = InteractableSelectMode.Single;
            // This script owns the constrained pose; do not let XRI move it
            // in a second update phase (the old source of snapping/jitter).
            grab.trackPosition = false;
            grab.trackRotation = false;
            grab.trackScale = false;
            grab.throwOnDetach = false;
            grab.movementType = XRBaseInteractable.MovementType.VelocityTracking;
            grab.colliders.Clear();
            foreach (var collider in GetComponentsInChildren<Collider>())
                if (collider.enabled) grab.colliders.Add(collider);
        }
        physicalColliders = GetComponentsInChildren<Collider>();

        if (interactable != null)
        {
            interactable.selectEntered.AddListener(OnGrabbed);
            interactable.selectExited.AddListener(OnReleased);
        }

        lastPosition = transform.position;
        lastRotation = transform.rotation;
        lastScale = transform.localScale;
    }

    private void SetupRigidbody()
    {
        rb = GetComponent<Rigidbody>();
        if (rb == null)
        {
            rb = gameObject.AddComponent<Rigidbody>();
        }

        rb.mass = 10f;
        rb.useGravity = false;
        rb.isKinematic = true;
        rb.interpolation = RigidbodyInterpolation.Interpolate;
        rb.collisionDetectionMode = CollisionDetectionMode.ContinuousSpeculative;
    }

    private void OnGrabbed(SelectEnterEventArgs args)
    {
        if (isNetworkLocked) return;
        SelectionHand = (args.interactorObject as Component)?.transform;
        if (FurnitureInteractionMode.Simple)
        { FurniturePropertyPanel.Show(this); return; }
        settling = false;
        settleGeneration++;
        FurniturePropertyPanel.Show(this);
        isBeingDragged = true;
        grabAnchor = args.interactorObject.GetAttachTransform(interactable);
        grabStartAnchor = grabAnchor.position;
        grabStartPosition = transform.position;
        grabHeight = transform.position.y;
        nextPlacementCheck = 0f;
        grabStartRotation = transform.rotation;
        lastPosition = grabStartPosition; lastRotation = grabStartRotation;
        anchorStartRotation = grabAnchor.rotation;
        hasValidPlacement = TryPlacement(grabStartPosition, grabStartRotation, out validPosition, out validRotation);
        deleteHeld = 0f;
        deletePending = false;
        deleteArmed = false; // Require release before a fresh long press.
        deleteTarget = this;
        lastUpdateTime = Time.unscaledTime;
        updateInterval = networkManager != null ? networkManager.FurnitureCheckpointSeconds : 5f;
        nextLease = Time.unscaledTime + 1f;
        if (!string.IsNullOrEmpty(objectId)) networkManager?.SendDragStart(objectId);
        Debug.Log($"[VRInteractable] {gameObject.name} 被抓住");

        if (rb != null)
        {
            rb.isKinematic = false;
            rb.constraints = RigidbodyConstraints.None;
            rb.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
            rb.maxAngularVelocity = 8f;
            rb.useGravity = Properties.gravity && Properties.attachment == "free";
        }
    }

    private void OnReleased(SelectExitEventArgs args)
    {
        if (!isBeingDragged) return;
        isBeingDragged = false;
        grabAnchor = null;
        if (deleteTarget == this) deleteTarget = null;
        Debug.Log($"[VRInteractable] {gameObject.name} 被释放");
        if (!deletePending && Properties.gravity && Properties.attachment == "free")
        {
            StartCoroutine(SettleAndCommit());
            return;
        }
        CommitReleasedPose();
    }

    private System.Collections.IEnumerator SettleAndCommit()
    {
        int generation = ++settleGeneration;
        settling = true;
        float deadline = Time.unscaledTime + 12f;
        float stable = 0f;
        // XRI restores the pre-grab kinematic/gravity state after selectExited.
        // Let that detach finish, then own physics until the object truly rests.
        yield return new WaitForFixedUpdate();
        while (generation == settleGeneration && settling && !isBeingDragged && Time.unscaledTime < deadline)
        {
            if (rb == null) break;
            EnsureSettlingPhysics();
            bool supported = FindSupportHeight(transform.position + Vector3.up * RotatedBounds(transform.rotation).min.y,
                transform.rotation, out float support) && Mathf.Abs(transform.position.y + RotatedBounds(transform.rotation).min.y - support) < .06f;
            stable = supported && rb.velocity.sqrMagnitude < .0009f && rb.angularVelocity.sqrMagnitude < .0025f
                ? stable + Time.fixedDeltaTime : 0f;
            if (stable >= .4f) break;
            yield return new WaitForFixedUpdate();
        }
        if (generation != settleGeneration || !settling || isBeingDragged) yield break;
        settling = false;
        if (rb != null) rb.constraints = RigidbodyConstraints.None;
        if (stable < .4f)
        {
            // No timeout snapshot in mid-air. Restore the last accepted state.
            FreezePhysics();
            Properties = lastSharedProperties.Copy();
            transform.SetPositionAndRotation(lastPosition, lastRotation);
            networkManager?.SendDragEnd(objectId);
            yield break;
        }
        CommitReleasedPose();
    }

    private void EnsureSettlingPhysics()
    {
        if (rb == null) return;
        if (rb.isKinematic) { rb.isKinematic = false; rb.WakeUp(); }
        rb.useGravity = true;
        rb.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
        rb.constraints = Properties.upright ? RigidbodyConstraints.FreezeRotationX | RigidbodyConstraints.FreezeRotationZ : RigidbodyConstraints.None;
    }

    private void CommitReleasedPose()
    {

        // Inertia belongs to the held preview. Release commits a stable,
        // validated pose, not an uncontrolled throw into another user's work.
        if (rb != null)
        {
            FreezePhysics();
            rb.useGravity = false;
        }

        if (deletePending)
        {
            networkManager?.SendDragEnd(objectId);
            return; // Server broadcast owns removal, not local Destroy.
        }
        Physics.SyncTransforms();
        bool valid = TryPlacement(transform.position, transform.rotation, out Vector3 settled, out Quaternion settledRotation);
        if (!valid && hasValidPlacement)
            valid = TryPlacement(validPosition, validRotation, out settled, out settledRotation);
        if (!valid)
            valid = TryPlacement(grabStartPosition, grabStartRotation, out settled, out settledRotation);
        transform.SetPositionAndRotation(valid ? settled : grabStartPosition, valid ? settledRotation : grabStartRotation);
        if (valid) SendPositionUpdate();
        else Debug.LogWarning("[VRInteractable] 没有无穿模的落点，保留操作前状态，不提交无效位置。");
        if (!string.IsNullOrEmpty(objectId)) networkManager?.SendDragEnd(objectId);
    }

    private void Update()
    {
        if (simpleEditing && Time.unscaledTime >= nextLease)
        { networkManager?.SendDragKeepalive(objectId); nextLease = Time.unscaledTime + 1f; }
        if (settling && Time.unscaledTime >= nextLease)
        { networkManager?.SendDragKeepalive(objectId); nextLease = Time.unscaledTime + 1f; }
        if (isBeingDragged && !deletePending)
        {
            if (Time.unscaledTime >= nextLease)
            {
                nextLease = Time.unscaledTime + 1f;
                networkManager?.SendDragKeepalive(objectId);
            }
            CheckForPositionChanges();
        }
    }

    private void LateUpdate()
    {
        if (!isBeingDragged || grabAnchor == null || deletePending) return;
        if (deleteTarget != this) return;
        var right = UnityEngine.XR.InputDevices.GetDeviceAtXRNode(UnityEngine.XR.XRNode.RightHand);
        bool pressed = right.TryGetFeatureValue(UnityEngine.XR.CommonUsages.secondaryButton, out bool down) && down;
        if (!pressed) deleteArmed = true;
        deleteHeld = pressed && deleteArmed ? deleteHeld + Time.unscaledDeltaTime : 0f;
        if (deleteHeld >= 1f && !string.IsNullOrEmpty(objectId) && networkManager != null)
        {
            deletePending = true;
            FreezePhysics();
            deleteArmed = false;
            networkManager.SendModelDelete(objectId);
            right.SendHapticImpulse(0, .5f, .15f);
            Debug.Log("[VRInteractable] 已请求删除整组家具，等待服务器确认");
        }
    }

    private void CheckForPositionChanges()
    {
        if (Properties.gravity && Properties.attachment == "free") return; // Only the rested pose is shared.
        if (Time.unscaledTime < nextPlacementCheck) return;
        nextPlacementCheck = Time.unscaledTime + .12f;
        if (!TryPlacement(transform.position, transform.rotation, out Vector3 candidate, out Quaternion candidateRotation)) return;
        validPosition = candidate;
        validRotation = candidateRotation;
        hasValidPlacement = true;
        bool positionChanged = Vector3.Distance(transform.position, lastPosition) > positionThreshold;
        bool rotationChanged = Quaternion.Angle(transform.rotation, lastRotation) > rotationThreshold;

        if ((positionChanged || rotationChanged) && Time.unscaledTime - lastUpdateTime > updateInterval)
        {
            // The transient tilted/lifted physics preview stays local. Both
            // clients receive only the same valid upright checkpoint.
            networkManager?.SendModelMove(objectId, candidate, candidateRotation, Vector3.one);
            lastPosition = candidate;
            lastRotation = candidateRotation;
            lastUpdateTime = Time.unscaledTime;
        }
    }

    public void SendPositionUpdate()
    {
        lastSharedProperties = Properties.Copy();
        if (string.IsNullOrEmpty(objectId))
        {
            return;
        }

        if (networkManager != null)
        {
            networkManager.SendModelMove(objectId, transform.position, transform.rotation, transform.localScale);
        }

        lastPosition = transform.position;
        lastRotation = transform.rotation;
        lastScale = transform.localScale;
    }

    private void ApplyPlacementConstraints()
    {
        float yaw = transform.eulerAngles.y;
        // Planner furniture stays grounded, but props detached from a preset
        // room shell keep the height they were baked at (desks, shelves,
        // rails): that height is part of the shared transform on the server.
        float height = keepsHeight ? (isBeingDragged ? grabHeight : transform.position.y) : 0f;
        Vector3 position = new Vector3(transform.position.x, height, transform.position.z);
        var loader = ObjLoaderManager.Singleton;
        if (loader != null)
            position = loader.ConstrainFurniturePosition(position, localSize, yaw);

        position.y = height;
        transform.SetPositionAndRotation(position, Quaternion.Euler(0f, yaw, 0f));
        transform.localScale = Vector3.one;
    }



    public void Initialize(string id, string prefab, Vector3 position, Quaternion rotation, Vector3 scale, bool isNetworkObject = false)
    {
        objectId = id;
        prefabName = prefab;
        isNetworkSpawned = isNetworkObject;
        keepsHeight = ObjLoaderManager.IsDemoPrefab(prefab);

        transform.position = new Vector3(position.x, keepsHeight ? position.y : 0f, position.z);
        transform.rotation = Quaternion.Euler(0f, rotation.eulerAngles.y, 0f);
        transform.localScale = Vector3.one;
        localSize = ObjLoaderManager.GetLocalRendererSize(gameObject);
        modelBounds = new Bounds(new Vector3(0, localSize.y * .5f, 0), localSize);
        // A baked group can be asymmetric. Do not shift its authored pose on
        // spawn; room bounds are enforced when a user actually drags it.
        if (!keepsHeight) ApplyPlacementConstraints();

        lastPosition = transform.position;
        lastRotation = transform.rotation;
        lastScale = Vector3.one;

        Debug.Log($"[VRInteractable] 初始化家具: {id}, 位置: {position}, 是否网络生成: {isNetworkObject}");
    }

    public void SetObjectId(string id)
    {
        objectId = id;
    }

    public void SetNetworkLocked(bool locked)
    {
        if (locked && simpleEditing)
        { simpleEditing = false; transform.SetPositionAndRotation(grabStartPosition, grabStartRotation); }
        if (locked) { settleGeneration++; settling = false; isBeingDragged = false; FreezePhysics(); }
        isNetworkLocked = locked;
        if (interactable != null) interactable.enabled = !locked;
    }

    public void CancelRejectedDrag()
    {
        if (simpleEditing) { transform.SetPositionAndRotation(grabStartPosition, grabStartRotation); simpleEditing = false; }
        settleGeneration++;
        settling = false;
        isBeingDragged = false;
        FreezePhysics();
        if (interactable != null)
        {
            interactable.enabled = false;
            interactable.enabled = !isNetworkLocked;
        }
        networkManager?.SendDragEnd(objectId);
    }

    private void OnDestroy()
    {
        if (networkManager != null) networkManager.OnError -= OnNetworkError;
        if (deleteTarget == this) deleteTarget = null;
        if (interactable != null)
        {
            interactable.selectEntered.RemoveListener(OnGrabbed);
            interactable.selectExited.RemoveListener(OnReleased);
        }
    }

    private void OnNetworkError(string message)
    {
        if (!deletePending) return;
        deletePending = false;
        deleteHeld = 0f;
        if (isBeingDragged && rb != null)
        {
            rb.isKinematic = false;
            rb.useGravity = Properties.gravity && Properties.attachment == "free";
            rb.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
        }
        // Keep the model until a successful server delete broadcast arrives.
    }

    private void FixedUpdate()
    {
        if (settling) { EnsureSettlingPhysics(); return; }
        if (!isBeingDragged || grabAnchor == null || deletePending || rb == null) return;
        Quaternion delta = grabAnchor.rotation * Quaternion.Inverse(anchorStartRotation);
        Vector3 target = grabAnchor.position + delta * (grabStartPosition - grabStartAnchor);
        Quaternion targetRotation = delta * grabStartRotation;
        if (Properties.upright) targetRotation = Quaternion.Euler(0, targetRotation.eulerAngles.y, 0);
        // Acceleration-limited spring following: inertia without transform
        // teleportation, so PhysX can stop/slide the compound body on contact.
        Vector3 velocity = Vector3.ClampMagnitude((target - rb.position) * 12f, 3f);
        rb.velocity = Vector3.MoveTowards(rb.velocity, velocity, 18f * Time.fixedDeltaTime);
        Quaternion error = targetRotation * Quaternion.Inverse(rb.rotation);
        error.ToAngleAxis(out float angle, out Vector3 axis);
        if (angle > 180f) angle -= 360f;
        Vector3 angular = angle == 0f ? Vector3.zero : Vector3.ClampMagnitude(axis * angle * Mathf.Deg2Rad * 10f, 6f);
        rb.angularVelocity = Vector3.MoveTowards(rb.angularVelocity, angular, 30f * Time.fixedDeltaTime);
    }

    private void FreezePhysics()
    {
        if (rb == null) return;
        if (!rb.isKinematic) { rb.velocity = Vector3.zero; rb.angularVelocity = Vector3.zero; }
        rb.collisionDetectionMode = CollisionDetectionMode.ContinuousSpeculative;
        rb.useGravity = false;
        rb.isKinematic = true;
        rb.constraints = RigidbodyConstraints.None;
    }

    private bool TryPlacement(Vector3 proposed, Quaternion orientation, out Vector3 position, out Quaternion rotation)
    {
        rotation = Properties.upright ? Quaternion.Euler(0f, orientation.eulerAngles.y, 0f) : orientation;
        position = proposed;
        var loader = ObjLoaderManager.Singleton;
        var ext = RotatedBounds(rotation);
        if (loader != null && loader.HasActiveRoomBounds)
        {
            var room = loader.ActiveRoomBounds;
            if (ext.size.x > room.size.x || ext.size.z > room.size.z || ext.size.y > room.size.y) return false;
            position.x = Mathf.Clamp(position.x, room.min.x - ext.min.x, room.max.x - ext.max.x);
            position.z = Mathf.Clamp(position.z, room.min.z - ext.min.z, room.max.z - ext.max.z);
            position.y = Mathf.Clamp(position.y, room.min.y - ext.min.y, room.max.y - ext.max.y);
            if (Properties.attachment == "floor") position.y = room.min.y - ext.min.y;
            if (Properties.attachment == "ceiling") position.y = room.max.y - ext.max.y;
        }
        else if (Properties.attachment != "free") return false;
        if (Properties.attachment != "free")
        {
            var directions = Properties.attachment == "wall"
                ? new[] { Vector3.right, Vector3.left, Vector3.back, Vector3.forward }
                : new[] { Properties.attachment == "floor" ? Vector3.down : Vector3.up };
            var origin = proposed + ext.center;
            float nearest = float.PositiveInfinity;
            Vector3 surface = Vector3.zero;
            Vector3 direction = Vector3.zero;
            foreach (var candidate in directions) {
                int count = gameObject.scene.GetPhysicsScene().Raycast(origin, candidate, supportHits, 50f, Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore);
                if (count == supportHits.Length) return false;
                for(int i=0;i<count;i++) {
                    var hit=supportHits[i];
                    if(hit.collider.transform.IsChildOf(transform) || !loader.IsRoomCollider(hit.collider) || Mathf.Abs(Vector3.Dot(hit.normal,candidate))<.8f) continue;
                    if(hit.distance < nearest) { nearest=hit.distance; surface=hit.point; direction=candidate; }
                }
            }
            if (float.IsPositiveInfinity(nearest)) return false;
            if (direction.x != 0) position.x = surface.x - (direction.x>0 ? ext.max.x : ext.min.x);
            if (direction.y != 0) position.y = surface.y - (direction.y>0 ? ext.max.y : ext.min.y);
            if (direction.z != 0) position.z = surface.z - (direction.z>0 ? ext.max.z : ext.min.z);
        }
        // Find actual support instead of pinning the item to its old height.
        // Three agreeing probes permit a little overhang but not balancing a
        // desk on one chair corner or leaving a prop suspended in the air.
        if (Properties.gravity && Properties.attachment == "free")
        {
            if (!FindSupportHeight(new Vector3(position.x, proposed.y + ext.min.y, position.z), rotation, out float supportHeight)) return false;
            position.y = supportHeight - ext.min.y;
        }
        Quaternion delta = rotation * Quaternion.Inverse(transform.rotation);
        foreach (var own in physicalColliders ?? new Collider[0])
        {
            if (own == null || !own.enabled || own.isTrigger) continue;
            Vector3 at = position + delta * (own.transform.position - transform.position);
            Quaternion facing = delta * own.transform.rotation;
            // Bounds broad phase is deliberately generous. The penetration
            // test below uses the actual collider rather than the group AABB.
            float radius = own.bounds.extents.magnitude + .03f;
            Vector3 center = position + delta * (own.bounds.center - transform.position);
            int count = gameObject.scene.GetPhysicsScene().OverlapSphere(center, radius, overlapBuffer,
                Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore);
            if (count == overlapBuffer.Length) return false; // Never accept a truncated query.
            for (int i = 0; i < count; i++)
            {
                var other = overlapBuffer[i];
                if (other.transform.IsChildOf(transform)) continue;
                var furniture = other.GetComponentInParent<VRInteractable>();
                if (furniture == null && (loader == null || !loader.IsRoomCollider(other))) continue;
                if (Physics.ComputePenetration(own, at, facing, other, other.transform.position,
                    other.transform.rotation, out _, out float depth) && depth > .025f) return false;
            }
        }
        return true;
    }

    private bool FindSupportHeight(Vector3 proposed, Quaternion rotation, out float height)
    {
        height = 0f;
        var loader = ObjLoaderManager.Singleton;
        float depth = loader != null && loader.HasActiveRoomBounds ? loader.ActiveRoomBounds.size.y + 2f : 20f;
        int found = 0;
        for (int probe = 0; probe < 5; probe++)
        {
            Vector3 offset = probe == 0 ? Vector3.zero : new Vector3(
                (probe <= 2 ? -1f : 1f) * localSize.x * .35f, 0,
                (probe % 2 == 0 ? -1f : 1f) * localSize.z * .35f);
            Vector3 origin = proposed + rotation * offset + Vector3.up * .1f;
            int count = gameObject.scene.GetPhysicsScene().Raycast(origin, Vector3.down, supportHits, depth,
                Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore);
            if (count == supportHits.Length) return false;
            float nearest = float.PositiveInfinity;
            float top = 0f;
            for (int i = 0; i < count; i++)
            {
                var hit = supportHits[i];
                if (hit.collider.transform.IsChildOf(transform) || hit.normal.y < .8f) continue;
                if (hit.collider.GetComponentInParent<VRInteractable>() == null
                    && (loader == null || !loader.IsRoomCollider(hit.collider))) continue;
                if (hit.distance < nearest) { nearest = hit.distance; top = hit.point.y; }
            }
            if (!float.IsPositiveInfinity(nearest)) supportHeights[found++] = top;
        }
        for (int i = 0; i < found; i++)
        {
            int agreeing = 0;
            for (int j = 0; j < found; j++) if (Mathf.Abs(supportHeights[i] - supportHeights[j]) < .03f) agreeing++;
            if (agreeing >= 3) { height = supportHeights[i]; return true; }
        }
        return false;
    }

    private Bounds RotatedBounds(Quaternion rotation)
    {
        var source = modelBounds.size.sqrMagnitude > 0 ? modelBounds : new Bounds(new Vector3(0, localSize.y*.5f, 0), localSize);
        var result = new Bounds(rotation * source.center, Vector3.zero);
        for (int i=0;i<8;i++) result.Encapsulate(rotation * (source.center + Vector3.Scale(source.extents,
            new Vector3((i&1)==0 ? -1:1, (i&2)==0 ? -1:1, (i&4)==0 ? -1:1))));
        return result;
    }
}
