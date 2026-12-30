// 测试夹具：一个 BepInEx 插件，带插件 GUID、硬/软依赖、不兼容声明与全套 Gunwright.Mod.*。
using System.Reflection;
using BepInEx;

[assembly: AssemblyVersion("3.1.4.0")]
[assembly: AssemblyFileVersion("3.1.4.0")]
[assembly: AssemblyMetadata("Gunwright.Mod.Id", "fixture.bepinex-plugin")]
[assembly: AssemblyMetadata("Gunwright.Mod.DisplayName", "Fixture BepInEx Plugin")]
[assembly: AssemblyMetadata("Gunwright.Mod.Description", "BepInEx 插件夹具。")]
[assembly: AssemblyMetadata("Gunwright.Mod.Authors", "Fixture Author")]
[assembly: AssemblyMetadata("Gunwright.Mod.Repository", "fixture/BepInExFixture")]
[assembly: AssemblyMetadata("Gunwright.Mod.Category", "utility")]
[assembly: AssemblyMetadata("Gunwright.Mod.License", "MIT")]

namespace BepInExFixture
{
    [BepInPlugin("fixture.bepinex-plugin", "Fixture BepInEx Plugin", "3.1.4")]
    // 三种依赖写法各来一份：单 GUID、带版本、带标志位（软依赖不算必需）。
    [BepInDependency("fixture.bepinex-dependency")]
    [BepInDependency("fixture.versioned-dependency", "2.0.0")]
    [BepInDependency("fixture.soft-dependency", DependencyFlags.SoftDependency)]
    [BepInIncompatibility("fixture.incompatible-plugin")]
    public class FixturePlugin : BasePlugin
    {
    }
}
