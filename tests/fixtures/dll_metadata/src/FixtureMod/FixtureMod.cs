// 测试夹具：一个「正常」的 MelonMod，带 MelonInfo、额外 credits 和全套 Gunwright.Mod.* 元数据。
using System.Reflection;
using MelonLoader;

[assembly: AssemblyVersion("1.2.0.0")]
[assembly: AssemblyFileVersion("1.2.3.4")]
[assembly: MelonInfo(
    typeof(FixtureMod.FixtureModMain),
    "Fixture Mod",
    "1.2.3",
    "Fixture Author",
    "https://example.invalid/fixture-mod")]
[assembly: MelonAdditionalCredits("Fixture Helper")]
// 依赖夹具：故意包含空白与重复项，用来验证读取端的裁剪与去重。
[assembly: MelonAdditionalDependencies("GunwrightDepth", " GunwrightModAPI ", "GunwrightDepth")]
[assembly: MelonIncompatibleAssemblies("LegacyOverhaul")]
[assembly: AssemblyMetadata("Gunwright.Mod.Id", "fixture.gunwright-mod")]
[assembly: AssemblyMetadata("Gunwright.Mod.KeybindingModId", "gunwright-fixture")]
[assembly: AssemblyMetadata("Gunwright.Mod.DisplayName", "Fixture Mod")]
[assembly: AssemblyMetadata("Gunwright.Mod.Description", "测试用夹具模组。")]
[assembly: AssemblyMetadata("Gunwright.Mod.Authors", "Fixture Author,Second Author")]
[assembly: AssemblyMetadata("Gunwright.Mod.Homepage", "https://example.invalid/")]
[assembly: AssemblyMetadata("Gunwright.Mod.Repository", "fixture/FixtureMod")]
[assembly: AssemblyMetadata("Gunwright.Mod.Category", "utility")]
[assembly: AssemblyMetadata("Gunwright.Mod.Tags", "fixture,test")]
[assembly: AssemblyMetadata("Gunwright.Mod.License", "AGPL-3.0-only")]
[assembly: AssemblyMetadata("Gunwright.Mod.ExperimentalFlag", "not-a-known-key")]
[assembly: AssemblyMetadata("RepositoryUrl", "https://example.invalid/fixture-mod.git")]

namespace FixtureMod
{
    public class FixtureModMain : MelonMod
    {
    }
}
