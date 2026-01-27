namespace Radiator.SensorService;

public sealed record ServicePaths(string RadiatorPath, string IntakePath, string RoomPath, string StatusPath, string AwairLastPath, string AwairDebugPath)
{
    public static ServicePaths FromOptions(SensorServiceOptions options)
    {
        return new ServicePaths(
            Path.Combine(options.BaseDir, options.RadiatorFileName),
            Path.Combine(options.BaseDir, options.IntakeFileName),
            Path.Combine(options.BaseDir, options.RoomFileName),
            Path.Combine(options.BaseDir, options.StatusFileName),
            Path.Combine(options.BaseDir, options.AwairLastFileName),
            Path.Combine(options.BaseDir, options.AwairDebugFileName));
    }
}
