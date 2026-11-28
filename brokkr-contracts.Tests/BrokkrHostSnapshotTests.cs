using System.Collections.Immutable;
using GameCult.Brokkr;
using MessagePack;

namespace Brokkr.Contracts.Tests;

public sealed class BrokkrHostSnapshotTests
{
    // Captured before the lists became ImmutableArray holders: the record payload must not change.
    private const string PayloadHex =
        "DC0013D92567616D6563756C742E62726F6B6B722E746F6F6C5F686F73745F736E617073686F742E7630B362726F6B6B722E756E6974795F656469746F72AC756E6974792D656469746F72A170A174A0A0A000900090919EA16FA0A0A0C2A00000A09195A163A0A0C29195A178A0A0A131C2A0A0A0909196A161A0A0C2C2A0C2C2C2C2C2";

    private static BrokkrHostSnapshot Populated() => new()
    {
        projectPath = "p",
        observedAt = "t",
        sceneObjects = ImmutableArray.Create(new BrokkrGameObjectSnapshot
        {
            objectId = "o",
            components = ImmutableArray.Create(new BrokkrComponentSnapshot
            {
                componentId = "c",
                properties = ImmutableArray.Create(new BrokkrSerializedPropertySnapshot { path = "x", value = "1" })
            })
        }),
        assets = ImmutableArray.Create(new BrokkrAssetSnapshot { path = "a" })
    };

    [Fact]
    public void ListsAreWholeValuesWithTheSameBytesAsArrays() =>
        Assert.Equal(PayloadHex, Convert.ToHexString(MessagePackSerializer.Serialize(Populated())));

    [Fact]
    public void PopulatedSnapshotIsAccepted() => Populated().RefuseDefaultLists();

    [Theory]
    [InlineData(12)]
    [InlineData(13)]
    public void NilListsDecodeToDefaultAndAreRefused(int key)
    {
        var fields = MessagePackSerializer.Deserialize<object?[]>(MessagePackSerializer.Serialize(Populated()));
        fields[key] = null;
        var snapshot = MessagePackSerializer.Deserialize<BrokkrHostSnapshot>(MessagePackSerializer.Serialize(fields));

        var error = Assert.Throws<InvalidOperationException>(snapshot.RefuseDefaultLists);
        Assert.Contains("default", error.Message);
    }

    [Fact]
    public void DefaultNestedListsAreRefused()
    {
        var snapshot = Populated();
        snapshot.sceneObjects[0].components = default;
        Assert.Throws<InvalidOperationException>(snapshot.RefuseDefaultLists);

        snapshot = Populated();
        snapshot.sceneObjects[0].components[0].properties = default;
        Assert.Throws<InvalidOperationException>(snapshot.RefuseDefaultLists);
    }
}
