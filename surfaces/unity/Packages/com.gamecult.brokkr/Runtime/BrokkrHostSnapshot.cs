using System;
using System.Collections.Immutable;
using GameCult.Caching;
using MessagePack;

namespace GameCult.Brokkr
{
    [CultDocument("brokkr.unity.host_snapshot", "brokkr.unity.host_snapshot.v0")]
    [MessagePackObject]
    [Serializable]
    public sealed class BrokkrHostSnapshot
    {
        [Key(0)] public string schema = "gamecult.brokkr.tool_host_snapshot.v0";
        [Key(1)] public string providerId = "brokkr.unity_editor";
        [Key(2)] public string toolKind = "unity-editor";
        [Key(3)] public string projectPath = "";
        [Key(4)] public string observedAt = "";
        [Key(5)] public string unityVersion = "";
        [Key(6)] public string productName = "";
        [Key(7)] public string activeScenePath = "";
        [Key(8)] public int openSceneCount;
        [Key(9)] public string[] selectedObjectNames = Array.Empty<string>();
        [Key(10)] public int assetCount;
        [Key(11)] public string[] capabilities = Array.Empty<string>();
        [Key(12)] public ImmutableArray<BrokkrGameObjectSnapshot> sceneObjects = ImmutableArray<BrokkrGameObjectSnapshot>.Empty;
        [Key(13)] public ImmutableArray<BrokkrAssetSnapshot> assets = ImmutableArray<BrokkrAssetSnapshot>.Empty;
        [Key(14)] public bool isPlaying;
        [Key(15)] public bool isPaused;
        [Key(16)] public bool isCompiling;
        [Key(17)] public bool isUpdating;
        // False means the editor executes no agent commands: the operator has not enabled the sink.
        [Key(18)] public bool agentCommandsEnabled;

        // The snapshot lists are whole values (ImmutableArray, no element ids): a store row from a writer that left
        // one nil decodes to a default array, which this refuses instead of letting a reader throw later.
        public void RefuseDefaultLists()
        {
            if (sceneObjects.IsDefault) throw new InvalidOperationException("Brokkr host snapshot sceneObjects is default, not a list.");
            if (assets.IsDefault) throw new InvalidOperationException("Brokkr host snapshot assets is default, not a list.");
            foreach (var sceneObject in sceneObjects)
            {
                if (sceneObject.components.IsDefault)
                    throw new InvalidOperationException($"Brokkr host snapshot object '{sceneObject.path}' components is default, not a list.");
                foreach (var component in sceneObject.components)
                    if (component.properties.IsDefault)
                        throw new InvalidOperationException($"Brokkr host snapshot component '{component.typeName}' properties is default, not a list.");
            }
        }
    }

    // Written by the editor, into the store, when the operator enables the command sink. The token is also kept in
    // the editor's own EditorPrefs; a store whose marker does not carry that token was not enabled by this editor,
    // so nothing in it runs (BrokkrCommandDrain). That stops a stale "enabled" from authorizing a re-cloned or
    // foreign store. It does not authenticate writers: anyone who can write .brokkr can write intents, and the
    // Allowed Actions policy is what limits them. Restoring a backup, a git checkout, or a sync-conflict copy of
    // this editor's own store carries a valid marker and can bring back intents that were already answered.
    [CultDocument("brokkr.unity.sink_enabled", "brokkr.unity.sink_enabled.v0")]
    [MessagePackObject]
    [Serializable]
    public sealed class BrokkrSinkEnabled
    {
        [Key(0)] public string schema = "gamecult.brokkr.sink_enabled.v0";
        [Key(1)] public string token = "";
        // Informational only; no decision reads it.
        [Key(2)] public string enabledAt = "";
    }

    [CultDocument("brokkr.unity.snapshot_receipt", "brokkr.unity.snapshot_receipt.v0")]
    [MessagePackObject]
    [Serializable]
    public sealed class BrokkrSnapshotReceipt
    {
        [Key(0)] public string schema = "";
        [Key(1)] public string providerId = "";
        [Key(2)] public string toolKind = "";
        [Key(3)] public string acceptedAt = "";
        [Key(4)] public string status = "";
    }

    [MessagePackObject]
    [Serializable]
    public sealed class BrokkrGameObjectSnapshot
    {
        [Key(0)] public string objectId = "";
        [Key(1)] public string name = "";
        [Key(2)] public string path = "";
        [Key(3)] public string scenePath = "";
        [Key(4)] public bool activeSelf;
        [Key(5)] public string tag = "";
        [Key(6)] public int layer;
        [Key(7)] public int childCount;
        [Key(8)] public string parentId = "";
        [Key(9)] public ImmutableArray<BrokkrComponentSnapshot> components = ImmutableArray<BrokkrComponentSnapshot>.Empty;
        [Key(10)] public string localPosition = "";
        [Key(11)] public string localEulerAngles = "";
        [Key(12)] public string localScale = "";
        [Key(13)] public string[] materialNames = Array.Empty<string>();
    }

    [MessagePackObject]
    [Serializable]
    public sealed class BrokkrComponentSnapshot
    {
        [Key(0)] public string componentId = "";
        [Key(1)] public string typeName = "";
        [Key(2)] public string assemblyQualifiedName = "";
        [Key(3)] public bool enabled;
        [Key(4)] public ImmutableArray<BrokkrSerializedPropertySnapshot> properties = ImmutableArray<BrokkrSerializedPropertySnapshot>.Empty;
    }

    [MessagePackObject]
    [Serializable]
    public sealed class BrokkrSerializedPropertySnapshot
    {
        [Key(0)] public string path = "";
        [Key(1)] public string displayName = "";
        [Key(2)] public string propertyType = "";
        [Key(3)] public string value = "";
        [Key(4)] public bool editable;
    }

    [MessagePackObject]
    [Serializable]
    public sealed class BrokkrAssetSnapshot
    {
        [Key(0)] public string path = "";
        [Key(1)] public string guid = "";
        [Key(2)] public string typeName = "";
        [Key(3)] public bool isPrefab;
        [Key(4)] public bool isScriptableObject;
        [Key(5)] public string name = "";
    }

    [CultDocument("brokkr.unity.command_intent", "brokkr.unity.command_intent.v0")]
    [MessagePackObject]
    [Serializable]
    public sealed class BrokkrUnityCommand
    {
        [Key(0)] public string schema = "gamecult.brokkr.unity_command.v0";
        [Key(1)] public string commandId = "";
        [Key(2)] public string action = "";
        [Key(3)] public string targetObjectId = "";
        [Key(4)] public string name = "";
        [Key(5)] public string componentType = "";
        [Key(6)] public string propertyPath = "";
        [Key(7)] public string value = "";
        [Key(8)] public string assetPath = "";
        [Key(9)] public string parentObjectId = "";
        [Key(10)] public string localPosition = "";
        [Key(11)] public string localEulerAngles = "";
        [Key(12)] public string localScale = "";
        // Editor view capture: viewKind is scene or game; outputPath is relative to .brokkr/captures (BrokkrCommandPolicy).
        [Key(13)] public string viewKind = "";
        [Key(14)] public string outputPath = "";
        [Key(15)] public int width;
        [Key(16)] public int height;
        // Who asked: a caller's name for itself, echoed on the receipt. Informational; admission never reads it.
        [Key(17)] public string requestedBy = "";
    }

    [MessagePackObject]
    [Serializable]
    public sealed class BrokkrUnityCommandEnvelope
    {
        [Key(0)] public BrokkrUnityCommand command;
    }

    [CultDocument("brokkr.unity.command_receipt", "brokkr.unity.command_receipt.v0")]
    [MessagePackObject]
    [Serializable]
    public sealed class BrokkrUnityCommandReceipt
    {
        [Key(0)] public string schema = "gamecult.brokkr.unity_command_receipt.v0";
        [Key(1)] public string commandId = "";
        [Key(2)] public string status = "";
        [Key(3)] public string message = "";
        [Key(4)] public string objectId = "";
        [Key(5)] public string observedAt = "";
        [Key(6)] public string requestedBy = "";
    }
}
