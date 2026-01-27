namespace Radiator.SensorService;

public sealed class SensorServiceOptions
{
    public string BaseDir { get; set; } = @"C:\Tools";
    public string SerialPort { get; set; } = "COM4";
    public int BaudRate { get; set; } = 115200;
    public string RadiatorId { get; set; } = "16035A";
    public string IntakeId { get; set; } = "1604BE";
    public int IntakeIntervalSeconds { get; set; } = 2;
    public int AwairIntervalSeconds { get; set; } = 60;
    public int RoomWriteIntervalSeconds { get; set; } = 60;
    public int HeartbeatIntervalSeconds { get; set; } = 30;
    public int WatchdogStaleSeconds { get; set; } = 120;
    public string StatusFileName { get; set; } = "radiator-status.json";
    public string ProcessPriority { get; set; } = "AboveNormal";
    public string AwairUrl { get; set; } = "http://192.168.1.207/air-data/latest";
    public string AwairLastFileName { get; set; } = "awair-last.json";
    public string AwairDebugFileName { get; set; } = "awair-debug.log";
    public int AwairTimeoutSeconds { get; set; } = 5;
    public string LogFileName { get; set; } = "sensor_service.log";
    public long LogFileMaxBytes { get; set; } = 2_000_000;
    public int LogFileRetained { get; set; } = 2;
    public string RadiatorFileName { get; set; } = "radiator-temp.sensor";
    public string IntakeFileName { get; set; } = "radiator-intake.sensor";
    public string RoomFileName { get; set; } = "radiator-room.sensor";
}
