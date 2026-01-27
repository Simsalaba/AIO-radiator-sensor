using System.Diagnostics;
using System.Globalization;
using System.IO.Ports;
using System.Text.Json;
using Microsoft.Extensions.Options;

namespace Radiator.SensorService;

public sealed class SensorServiceWorker : BackgroundService
{
    private static readonly TimeSpan WriterTick = TimeSpan.FromMilliseconds(500);
    private static readonly TimeSpan ReconnectDelay = TimeSpan.FromSeconds(5);

    private readonly ILogger<SensorServiceWorker> _logger;
    private readonly SensorState _state;
    private readonly SensorServiceOptions _options;
    private readonly IHttpClientFactory _httpClientFactory;
    private readonly object _fileWriteLock = new();
    private DateTimeOffset? _radiatorWarnedUtc;
    private DateTimeOffset? _intakeWarnedUtc;
    private DateTimeOffset? _roomWarnedUtc;
    private bool _radiatorWasStale;
    private bool _intakeWasStale;
    private bool _roomWasStale;

    public SensorServiceWorker(
        ILogger<SensorServiceWorker> logger,
        IOptions<SensorServiceOptions> options,
        SensorState state,
        IHttpClientFactory httpClientFactory)
    {
        _logger = logger;
        _state = state;
        _options = options.Value;
        _httpClientFactory = httpClientFactory;
    }

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        Directory.CreateDirectory(_options.BaseDir);
        var paths = ServicePaths.FromOptions(_options);

        _logger.LogInformation("Sensor service starting. BaseDir: {BaseDir}", _options.BaseDir);
        WriteDebugLine(paths.AwairDebugPath, $"Service starting. BaseDir={_options.BaseDir} AwairUrl={_options.AwairUrl}");
        TrySetProcessPriority();

        var serialTask = Task.Run(() => RunSerialLoopAsync(stoppingToken), stoppingToken);
        var awairTask = Task.Run(() => RunAwairLoopAsync(paths, stoppingToken), stoppingToken);
        var writerTask = Task.Run(() => RunWriterLoopAsync(paths, stoppingToken), stoppingToken);

        try
        {
            await Task.WhenAll(serialTask, awairTask, writerTask);
        }
        catch (OperationCanceledException)
        {
            // Normal shutdown.
        }
    }

    private async Task RunSerialLoopAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                using var serial = new SerialPort(_options.SerialPort, _options.BaudRate)
                {
                    NewLine = "\n",
                    ReadTimeout = 1000
                };

                serial.Open();
                serial.DiscardInBuffer();
                _logger.LogInformation("Serial connected on {Port}", _options.SerialPort);

                while (!stoppingToken.IsCancellationRequested)
                {
                    string? line;
                    try
                    {
                        line = serial.ReadLine();
                    }
                    catch (TimeoutException)
                    {
                        continue;
                    }

                    if (string.IsNullOrWhiteSpace(line))
                    {
                        continue;
                    }

                    ParseSerialLine(line);
                }
            }
            catch (OperationCanceledException)
            {
                break;
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Serial loop error. Reconnecting in 5s.");
                try
                {
                    await Task.Delay(ReconnectDelay, stoppingToken);
                }
                catch (OperationCanceledException)
                {
                    break;
                }
            }
        }
    }

    private void ParseSerialLine(string line)
    {
        var entries = line.Trim().Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        foreach (var entry in entries)
        {
            var parts = entry.Split(':', 2, StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
            if (parts.Length != 2)
            {
                continue;
            }

            var sensorId = parts[0];
            var value = parts[1];
            if (sensorId.Equals(_options.RadiatorId, StringComparison.OrdinalIgnoreCase))
            {
                _state.UpdateRadiator(value);
            }
            else if (sensorId.Equals(_options.IntakeId, StringComparison.OrdinalIgnoreCase))
            {
                _state.UpdateIntake(value);
            }
        }
    }

    private async Task RunAwairLoopAsync(ServicePaths paths, CancellationToken stoppingToken)
    {
        var interval = TimeSpan.FromSeconds(_options.AwairIntervalSeconds);
        var client = _httpClientFactory.CreateClient("Awair");

        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                WriteDebugLine(paths.AwairDebugPath, "Awair request start");
                using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(stoppingToken);
                timeoutCts.CancelAfter(TimeSpan.FromSeconds(_options.AwairTimeoutSeconds));

                using var response = await client.GetAsync(
                    _options.AwairUrl,
                    HttpCompletionOption.ResponseHeadersRead,
                    timeoutCts.Token);

                var body = await response.Content.ReadAsStringAsync(timeoutCts.Token);
                WriteAwairBody(paths.AwairLastPath, body);
                WriteDebugLine(paths.AwairDebugPath, $"Awair response {((int)response.StatusCode)} length={body.Length}");
                response.EnsureSuccessStatusCode();
                var temp = TryExtractTemp(body);

                if (temp is not null)
                {
                    var tempText = temp.Value.ToString(CultureInfo.InvariantCulture);
                    _state.UpdateRoom(tempText);
                    WriteAtomic(paths.RoomPath, tempText);
                    _state.MarkRoomWritten();
                    WriteAwairBody(paths.AwairLastPath, body);
                    WriteDebugLine(paths.AwairDebugPath, $"Awair OK temp={tempText} wrote={paths.RoomPath}");
                    _logger.LogInformation("Awair fetch success ({Temp}C) -> {RoomPath}", tempText, paths.RoomPath);
                }
                else
                {
                    WriteDebugLine(paths.AwairDebugPath, "Awair missing temp value");
                    WriteAwairBody(paths.AwairLastPath, body);
                    _logger.LogWarning(
                        "Awair response missing temp value. Body={Body}",
                        Truncate(body, 400));
                }
            }
            catch (OperationCanceledException) when (!stoppingToken.IsCancellationRequested)
            {
                WriteDebugLine(paths.AwairDebugPath, "Awair request timed out");
                _logger.LogWarning("Awair request timed out after {Seconds}s", _options.AwairTimeoutSeconds);
            }
            catch (OperationCanceledException)
            {
                break;
            }
            catch (Exception ex)
            {
                WriteDebugLine(paths.AwairDebugPath, $"Awair fetch failed: {ex.Message}");
                WriteAwairError(paths.AwairLastPath, ex);
                _logger.LogWarning(ex, "Awair fetch failed.");
            }

            try
            {
                await Task.Delay(interval, stoppingToken);
            }
            catch (OperationCanceledException)
            {
                break;
            }
        }
    }

    private async Task RunWriterLoopAsync(ServicePaths paths, CancellationToken stoppingToken)
    {
        var intakeInterval = TimeSpan.FromSeconds(_options.IntakeIntervalSeconds);
        var intakeTimer = Stopwatch.StartNew();
        var roomInterval = TimeSpan.FromSeconds(_options.RoomWriteIntervalSeconds);
        var roomTimer = Stopwatch.StartNew();
        var heartbeatInterval = TimeSpan.FromSeconds(_options.HeartbeatIntervalSeconds);
        var heartbeatTimer = Stopwatch.StartNew();

        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                var snapshot = _state.Snapshot();

                if (!string.IsNullOrWhiteSpace(snapshot.Radiator))
                {
                    WriteAtomic(paths.RadiatorPath, snapshot.Radiator);
                    _state.MarkRadiatorWritten();
                }

                if (!string.IsNullOrWhiteSpace(snapshot.Intake) && intakeTimer.Elapsed >= intakeInterval)
                {
                    WriteAtomic(paths.IntakePath, snapshot.Intake);
                    _state.MarkIntakeWritten();
                    intakeTimer.Restart();
                }

                if (!string.IsNullOrWhiteSpace(snapshot.Room) && roomTimer.Elapsed >= roomInterval)
                {
                    WriteAtomic(paths.RoomPath, snapshot.Room);
                    _state.MarkRoomWritten();
                    roomTimer.Restart();
                }

                if (heartbeatTimer.Elapsed >= heartbeatInterval)
                {
                    var heartbeatSnapshot = _state.Snapshot();
                    WriteStatus(paths.StatusPath, heartbeatSnapshot);
                    _logger.LogInformation(
                        "Heartbeat: radiator={Radiator} intake={Intake} room={Room}",
                        heartbeatSnapshot.Radiator ?? "n/a",
                        heartbeatSnapshot.Intake ?? "n/a",
                        heartbeatSnapshot.Room ?? "n/a");
                    CheckWatchdog(heartbeatSnapshot);
                    heartbeatTimer.Restart();
                }
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Writer loop error.");
            }

            try
            {
                await Task.Delay(WriterTick, stoppingToken);
            }
            catch (OperationCanceledException)
            {
                break;
            }
        }
    }

    private void WriteAtomic(string path, string value)
    {
        var tempPath = path + ".tmp";
        try
        {
            lock (_fileWriteLock)
            {
                File.WriteAllText(tempPath, value.Trim());
                File.Move(tempPath, path, true);
            }
        }
        catch (Exception ex)
        {
            _logger.LogError(ex, "Write error on {Path}", path);
        }
    }

    private void WriteStatus(string path, SensorSnapshot snapshot)
    {
        var payload = new StatusPayload
        {
            TimestampUtc = DateTimeOffset.UtcNow,
            Radiator = StatusSensor.FromSnapshot(snapshot.Radiator, snapshot.RadiatorUpdatedUtc, snapshot.RadiatorWrittenUtc),
            Intake = StatusSensor.FromSnapshot(snapshot.Intake, snapshot.IntakeUpdatedUtc, snapshot.IntakeWrittenUtc),
            Room = StatusSensor.FromSnapshot(snapshot.Room, snapshot.RoomUpdatedUtc, snapshot.RoomWrittenUtc)
        };

        try
        {
            var json = JsonSerializer.Serialize(payload, new JsonSerializerOptions
            {
                PropertyNamingPolicy = JsonNamingPolicy.CamelCase
            });
            WriteAtomicRaw(path, json);
        }
        catch (Exception ex)
        {
            _logger.LogError(ex, "Status write error on {Path}", path);
        }
    }

    private void WriteAtomicRaw(string path, string content)
    {
        var tempPath = path + ".tmp";
        lock (_fileWriteLock)
        {
            File.WriteAllText(tempPath, content);
            File.Move(tempPath, path, true);
        }
    }

    private void WriteAwairBody(string path, string body)
    {
        try
        {
            WriteAtomicRaw(path, body);
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "Failed to write Awair response body to {Path}", path);
        }
    }

    private void WriteAwairError(string path, Exception ex)
    {
        try
        {
            var payload = JsonSerializer.Serialize(new
            {
                timestampUtc = DateTimeOffset.UtcNow,
                error = ex.Message
            }, new JsonSerializerOptions { PropertyNamingPolicy = JsonNamingPolicy.CamelCase });
            WriteAtomicRaw(path, payload);
        }
        catch
        {
            // Swallow all errors to avoid cascading failures.
        }
    }

    private void WriteDebugLine(string path, string message)
    {
        try
        {
            var line = $"{DateTimeOffset.Now:yyyy-MM-dd HH:mm:ss.fff zzz} {message}{Environment.NewLine}";
            lock (_fileWriteLock)
            {
                File.AppendAllText(path, line);
            }
        }
        catch
        {
            // Swallow all errors to avoid cascading failures.
        }
    }

    private void CheckWatchdog(SensorSnapshot snapshot)
    {
        var now = DateTimeOffset.UtcNow;
        var threshold = TimeSpan.FromSeconds(_options.WatchdogStaleSeconds);

        CheckSensor("radiator", snapshot.RadiatorUpdatedUtc, ref _radiatorWarnedUtc, ref _radiatorWasStale, now, threshold);
        CheckSensor("intake", snapshot.IntakeUpdatedUtc, ref _intakeWarnedUtc, ref _intakeWasStale, now, threshold);
        CheckSensor("room", snapshot.RoomUpdatedUtc, ref _roomWarnedUtc, ref _roomWasStale, now, threshold);
    }

    private void CheckSensor(
        string name,
        DateTimeOffset? updatedUtc,
        ref DateTimeOffset? lastWarnUtc,
        ref bool wasStale,
        DateTimeOffset now,
        TimeSpan threshold)
    {
        var stale = !updatedUtc.HasValue || (now - updatedUtc.Value) > threshold;

        if (stale)
        {
            if (!lastWarnUtc.HasValue || (now - lastWarnUtc.Value) > threshold)
            {
                var age = updatedUtc.HasValue ? (now - updatedUtc.Value).TotalSeconds.ToString("F0") : "n/a";
                _logger.LogWarning("Watchdog: {Sensor} stale (last update {AgeSeconds}s ago).", name, age);
                lastWarnUtc = now;
            }

            wasStale = true;
            return;
        }

        if (wasStale)
        {
            _logger.LogInformation("Watchdog: {Sensor} recovered.", name);
        }

        wasStale = false;
        lastWarnUtc = null;
    }

    private void TrySetProcessPriority()
    {
        if (string.IsNullOrWhiteSpace(_options.ProcessPriority))
        {
            return;
        }

        try
        {
            var priority = Enum.Parse<ProcessPriorityClass>(_options.ProcessPriority, ignoreCase: true);
            Process.GetCurrentProcess().PriorityClass = priority;
            _logger.LogInformation("Process priority set to {Priority}.", priority);
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "Failed to set process priority to {Priority}.", _options.ProcessPriority);
        }
    }

    private static double? TryExtractTemp(string body)
    {
        if (string.IsNullOrWhiteSpace(body))
        {
            return null;
        }

        try
        {
            using var doc = JsonDocument.Parse(body);
            var root = doc.RootElement;

            if (TryGetTempFromElement(root, out var temp))
            {
                return temp;
            }

            if (TryGetProperty(root, "data", out var data))
            {
                if (data.ValueKind == JsonValueKind.Array && data.GetArrayLength() > 0)
                {
                    var first = data[0];
                    if (TryGetTempFromElement(first, out temp))
                    {
                        return temp;
                    }
                }
                else if (data.ValueKind == JsonValueKind.Object && TryGetTempFromElement(data, out temp))
                {
                    return temp;
                }
            }
        }
        catch
        {
            return TryExtractTempFromText(body);
        }

        return null;
    }

    private static bool TryGetTempFromElement(JsonElement element, out double temp)
    {
        if (TryGetProperty(element, "temp", out var value)
            || TryGetProperty(element, "temperature", out value)
            || TryGetProperty(element, "temp_c", out value))
        {
            if (value.ValueKind == JsonValueKind.Number && value.TryGetDouble(out temp))
            {
                return true;
            }

            if (value.ValueKind == JsonValueKind.String && double.TryParse(
                    value.GetString(),
                    NumberStyles.Float,
                    CultureInfo.InvariantCulture,
                    out temp))
            {
                return true;
            }
        }

        temp = default;
        return false;
    }

    private static double? TryExtractTempFromText(string body)
    {
        var match = System.Text.RegularExpressions.Regex.Match(
            body,
            "\"temp\"\\s*:\\s*(-?\\d+(?:\\.\\d+)?)",
            System.Text.RegularExpressions.RegexOptions.IgnoreCase);

        if (match.Success && double.TryParse(
                match.Groups[1].Value,
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out var temp))
        {
            return temp;
        }

        return null;
    }

    private static bool TryGetProperty(JsonElement element, string name, out JsonElement value)
    {
        if (element.ValueKind == JsonValueKind.Object)
        {
            foreach (var prop in element.EnumerateObject())
            {
                if (prop.NameEquals(name) || prop.NameEquals(name.AsSpan()))
                {
                    value = prop.Value;
                    return true;
                }

                if (prop.Name.Equals(name, StringComparison.OrdinalIgnoreCase))
                {
                    value = prop.Value;
                    return true;
                }
            }
        }

        value = default;
        return false;
    }

    private static string Truncate(string value, int maxLength)
    {
        if (value.Length <= maxLength)
        {
            return value;
        }
        return value.Substring(0, maxLength);
    }

    private sealed class StatusPayload
    {
        public DateTimeOffset TimestampUtc { get; set; }
        public StatusSensor Radiator { get; set; } = StatusSensor.Empty;
        public StatusSensor Intake { get; set; } = StatusSensor.Empty;
        public StatusSensor Room { get; set; } = StatusSensor.Empty;
    }

    private sealed class StatusSensor
    {
        public static readonly StatusSensor Empty = new();

        public string? Value { get; set; }
        public DateTimeOffset? LastUpdateUtc { get; set; }
        public DateTimeOffset? LastWriteUtc { get; set; }

        public static StatusSensor FromSnapshot(string? value, DateTimeOffset? updatedUtc, DateTimeOffset? writtenUtc)
        {
            return new StatusSensor
            {
                Value = value,
                LastUpdateUtc = updatedUtc,
                LastWriteUtc = writtenUtc
            };
        }
    }
}
