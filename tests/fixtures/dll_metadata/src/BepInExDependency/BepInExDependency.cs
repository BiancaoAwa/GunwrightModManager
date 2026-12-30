// 测试夹具：GUID 与 BepInExFixture 的硬依赖同名的最小插件，用来验证按插件 GUID 解析依赖。
using System.Reflection;
using BepInEx;

[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]
[assembly: AssemblyMetadata("Gunwright.Mod.Id", "fixture.bepinex-dependency")]
[assembly: AssemblyMetadata("Gunwright.Mod.DisplayName", "Fixture BepInEx Dependency")]
[assembly: AssemblyMetadata("Gunwright.Mod.Authors", "Fixture Author")]
[assembly: AssemblyMetadata("Gunwright.Mod.Repository", "fixture/BepInExDependency")]
[assembly: AssemblyMetadata("Gunwright.Mod.Category", "library")]
[assembly: AssemblyMetadata("Gunwright.Mod.License", "MIT")]

namespace BepInExDependency
{
    [BepInPlugin("fixture.bepinex-dependency", "Fixture BepInEx Dependency", "1.0.0")]
    public class FixtureDependency : BasePlugin
    {
    }
}
