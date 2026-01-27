using System.Diagnostics;
using System.Globalization;
using System.Text.Json;

namespace Radiator.SensorService.Tray;

static class Program
{
    [STAThread]
    static void Main()
    {
        ApplicationConfiguration.Initialize();
        Application.Run(new TrayAppContext());
    }
}

sealed class TrayAppContext : ApplicationContext
{
    private readonly NotifyIcon _notifyIcon;
    private readonly System.Windows.Forms.Timer _timer;
    private readonly Icon _okIcon = SystemIcons.Application;
    private readonly Icon _warnIcon = SystemIcons.Warning;
    private DateTimeOffset? _lastUpdateUtc;
    private StatusSnapshot? _lastSnapshot;
    private string? _statusPath;
    private string? _configPath;
    private DateTime _configLastWrite;
    private int _staleSeconds = 120;

    public TrayAppContext()
    {
        _notifyIcon = new NotifyIcon
        {
            Icon = _okIcon,
            Visible = true,
            Text = "Radiator Sensor Service"
        };

        var menu = new ContextMenuStrip();
        menu.Items.Add("Open status file", null, (_, _) => OpenFile(_statusPath));
        menu.Items.Add("Open config", null, (_, _) => OpenFile(_configPath));
        menu.Items.Add("Details", null, (_, _) => ShowDetails());
        menu.Items.Add("Exit", null, (_, _) => ExitThread());
        _notifyIcon.ContextMenuStrip = menu;
        _notifyIcon.DoubleClick += (_, _) => ShowDetails();

        _timer = new System.Windows.Forms.Timer { Interval = 5000 };
        _timer.Tick += (_, _) => RefreshStatus();
        _timer.Start();

        RefreshStatus();
    }

    protected override void ExitThreadCore()
    {
        _timer.Stop();
        _notifyIcon.Visible = false;
        _notifyIcon.Dispose();
        base.ExitThreadCore();
    }

    private void RefreshStatus()
    {
        LoadConfigIfNeeded();

        if (string.IsNullOrWhiteSpace(_statusPath) || !File.Exists(_statusPath))
        {
            _lastSnapshot = null;
            _lastUpdateUtc = null;
            UpdateUi("Status unavailable", isStale: true);
            return;
        }

        try
        {
            var json = File.ReadAllText(_statusPath);
            _lastSnapshot = ParseStatus(json);
            _lastUpdateUtc = _lastSnapshot?.LastUpdateUtc;
            var age = _lastUpdateUtc.HasValue ? DateTimeOffset.UtcNow - _lastUpdateUtc.Value : (TimeSpan?)null;
            var isStale = !age.HasValue || age.Value.TotalSeconds > _staleSeconds;

            var text = _lastUpdateUtc.HasValue
                ? $"Last update: {FormatAge(age!.Value)}"
                : "No sensor data yet";

            UpdateUi(text, isStale);
        }
        catch
        {
            UpdateUi("Status read failed", isStale: true);
        }
    }

    private void LoadConfigIfNeeded()
    {
        if (_configPath == null)
        {
            var baseDir = AppContext.BaseDirectory;
            var primary = Path.Combine(baseDir, "appsettings.json");
            var parentDir = Directory.GetParent(baseDir)?.FullName;
            var secondary = parentDir == null ? null : Path.Combine(parentDir, "appsettings.json");

            _configPath = File.Exists(primary) ? primary : secondary;
        }

        if (string.IsNullOrWhiteSpace(_configPath) || !File.Exists(_configPath))
        {
            _statusPath = Path.Combine(@"C:\Tools", "radiator-status.json");
            _staleSeconds = 120;
            return;
        }

        var lastWrite = File.GetLastWriteTimeUtc(_configPath);
        if (lastWrite == _configLastWrite && _statusPath != null)
        {
            return;
        }

        _configLastWrite = lastWrite;

        try
        {
            var json = File.ReadAllText(_configPath);
            var settings = JsonSerializer.Deserialize<AppSettings>(json);
            var baseDir = settings?.SensorService?.BaseDir ?? @"C:\Tools";
            var statusFile = settings?.SensorService?.StatusFileName ?? "radiator-status.json";
            _staleSeconds = settings?.SensorService?.WatchdogStaleSeconds ?? 120;
            _statusPath = Path.Combine(baseDir, statusFile);
        }
        catch
        {
            _statusPath = Path.Combine(@"C:\Tools", "radiator-status.json");
            _staleSeconds = 120;
        }
    }

    private void UpdateUi(string text, bool isStale)
    {
        _notifyIcon.Icon = isStale ? _warnIcon : _okIcon;
        _notifyIcon.Text = TrimTooltip(text);
    }

    private void ShowDetails()
    {
        if (_lastSnapshot == null)
        {
            MessageBox.Show("No status data available.", "Radiator Sensor Service");
            return;
        }

        var rad = FormatSensor("Radiator", _lastSnapshot.Radiator);
        var intake = FormatSensor("Intake", _lastSnapshot.Intake);
        var room = FormatSensor("Room", _lastSnapshot.Room);
        var last = _lastSnapshot.LastUpdateUtc.HasValue
            ? _lastSnapshot.LastUpdateUtc.Value.ToLocalTime().ToString("g", CultureInfo.CurrentCulture)
            : "n/a";

        var message = string.Join(Environment.NewLine, new[]
        {
            $"Last update: {last}",
            rad,
            intake,
            room
        });

        MessageBox.Show(message, "Radiator Sensor Service");
    }

    private static string FormatSensor(string name, SensorInfo? info)
    {
        if (info == null || string.IsNullOrWhiteSpace(info.Value))
        {
            return $"{name}: n/a";
        }

        var updated = info.LastUpdateUtc.HasValue
            ? info.LastUpdateUtc.Value.ToLocalTime().ToString("g", CultureInfo.CurrentCulture)
            : "n/a";

        return $"{name}: {info.Value} (updated {updated})";
    }

    private static void OpenFile(string? path)
    {
        if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
        {
            return;
        }

        Process.Start(new ProcessStartInfo(path) { UseShellExecute = true });
    }

    private static string TrimTooltip(string text)
    {
        const int max = 63;
        if (text.Length <= max)
        {
            return text;
        }
        return text.Substring(0, max);
    }

    private static string FormatAge(TimeSpan age)
    {
        if (age.TotalSeconds < 60)
        {
            return $"{Math.Max(0, (int)age.TotalSeconds)}s ago";
        }
        if (age.TotalMinutes < 60)
        {
            return $"{(int)age.TotalMinutes}m ago";
        }
        return $"{(int)age.TotalHours}h ago";
    }

    private static StatusSnapshot? ParseStatus(string json)
    {
        using var doc = JsonDocument.Parse(json);
        var root = doc.RootElement;

        var radiator = ParseSensor(root, "radiator");
        var intake = ParseSensor(root, "intake");
        var room = ParseSensor(root, "room");

        var lastUpdate = new[] { radiator?.LastUpdateUtc, intake?.LastUpdateUtc, room?.LastUpdateUtc }
            .Where(t => t.HasValue)
            .Select(t => t!.Value)
            .DefaultIfEmpty()
            .Max();

        return new StatusSnapshot(radiator, intake, room, lastUpdate == default ? null : lastUpdate);
    }

    private static SensorInfo? ParseSensor(JsonElement root, string name)
    {
        if (!TryGetProperty(root, name, out var element))
        {
            return null;
        }

        var value = TryGetProperty(element, "value", out var v) ? v.GetString() : null;
        var lastUpdate = ParseDateTime(element, "lastUpdateUtc");
        return new SensorInfo(value, lastUpdate);
    }

    private static DateTimeOffset? ParseDateTime(JsonElement element, string property)
    {
        if (!TryGetProperty(element, property, out var value))
        {
            return null;
        }
        if (value.ValueKind != JsonValueKind.String)
        {
            return null;
        }
        if (DateTimeOffset.TryParse(value.GetString(), CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal, out var parsed))
        {
            return parsed.ToUniversalTime();
        }
        return null;
    }

    private static bool TryGetProperty(JsonElement element, string name, out JsonElement value)
    {
        if (element.TryGetProperty(name, out value))
        {
            return true;
        }

        var pascal = char.ToUpperInvariant(name[0]) + name.Substring(1);
        if (element.TryGetProperty(pascal, out value))
        {
            return true;
        }

        var camel = char.ToLowerInvariant(name[0]) + name.Substring(1);
        if (element.TryGetProperty(camel, out value))
        {
            return true;
        }

        value = default;
        return false;
    }

    private sealed class AppSettings
    {
        public SensorServiceSection? SensorService { get; set; }
    }

    private sealed class SensorServiceSection
    {
        public string? BaseDir { get; set; }
        public string? StatusFileName { get; set; }
        public int? WatchdogStaleSeconds { get; set; }
    }

    private sealed record SensorInfo(string? Value, DateTimeOffset? LastUpdateUtc);

    private sealed record StatusSnapshot(
        SensorInfo? Radiator,
        SensorInfo? Intake,
        SensorInfo? Room,
        DateTimeOffset? LastUpdateUtc);
}
