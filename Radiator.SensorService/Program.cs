using System.Net.Http;
using Microsoft.Extensions.Options;
using Radiator.SensorService;

var builder = Host.CreateApplicationBuilder(args);

builder.Services.AddWindowsService(options =>
{
    options.ServiceName = "Radiator Sensor Service";
});

builder.Services.Configure<SensorServiceOptions>(builder.Configuration.GetSection("SensorService"));
builder.Services.AddSingleton<SensorState>();
builder.Services.AddHttpClient("Awair", (sp, client) =>
{
    var opts = sp.GetRequiredService<IOptions<SensorServiceOptions>>().Value;
    client.Timeout = TimeSpan.FromSeconds(opts.AwairTimeoutSeconds);
}).ConfigurePrimaryHttpMessageHandler(sp =>
{
    var opts = sp.GetRequiredService<IOptions<SensorServiceOptions>>().Value;
    return new SocketsHttpHandler
    {
        UseProxy = false,
        Proxy = null,
        ConnectTimeout = TimeSpan.FromSeconds(opts.AwairTimeoutSeconds)
    };
});
builder.Services.AddHostedService<SensorServiceWorker>();

builder.Logging.ClearProviders();
builder.Logging.AddConsole();
if (OperatingSystem.IsWindows())
{
    builder.Logging.AddEventLog();
}
var baseDir = builder.Configuration.GetSection("SensorService").GetValue<string>("BaseDir") ?? @"C:\Tools";
var logFileName = builder.Configuration.GetSection("SensorService").GetValue<string>("LogFileName") ?? "sensor_service.log";
var logFileMaxBytes = builder.Configuration.GetSection("SensorService").GetValue<long?>("LogFileMaxBytes") ?? 2_000_000;
var logFileRetained = builder.Configuration.GetSection("SensorService").GetValue<int?>("LogFileRetained") ?? 2;
var logPath = Path.Combine(baseDir, logFileName);
builder.Logging.AddProvider(new FileLoggerProvider(logPath, logFileMaxBytes, logFileRetained));

var host = builder.Build();
host.Run();
