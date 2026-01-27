using System.Collections.Concurrent;

namespace Radiator.SensorService;

public sealed class FileLoggerProvider : ILoggerProvider
{
    private readonly string _logPath;
    private readonly long _maxBytes;
    private readonly int _retainedFiles;
    private readonly ConcurrentDictionary<string, FileLogger> _loggers = new(StringComparer.OrdinalIgnoreCase);

    public FileLoggerProvider(string logPath, long maxBytes, int retainedFiles)
    {
        _logPath = logPath;
        _maxBytes = maxBytes;
        _retainedFiles = retainedFiles;
    }

    public ILogger CreateLogger(string categoryName)
    {
        return _loggers.GetOrAdd(categoryName, _ => new FileLogger(_logPath, _maxBytes, _retainedFiles));
    }

    public void Dispose()
    {
        _loggers.Clear();
    }
}

public sealed class FileLogger : ILogger
{
    private static readonly object WriteLock = new();
    private readonly string _logPath;
    private readonly long _maxBytes;
    private readonly int _retainedFiles;

    public FileLogger(string logPath, long maxBytes, int retainedFiles)
    {
        _logPath = logPath;
        _maxBytes = maxBytes;
        _retainedFiles = retainedFiles;
    }

    public IDisposable BeginScope<TState>(TState state) where TState : notnull => NullScope.Instance;

    public bool IsEnabled(LogLevel logLevel) => logLevel != LogLevel.None;

    public void Log<TState>(LogLevel logLevel, EventId eventId, TState state, Exception? exception,
        Func<TState, Exception?, string> formatter)
    {
        if (!IsEnabled(logLevel))
        {
            return;
        }

        var message = formatter(state, exception);
        if (string.IsNullOrWhiteSpace(message) && exception == null)
        {
            return;
        }

        try
        {
            lock (WriteLock)
            {
                EnsureDirectory();
                RollIfNeeded();

                var line = $"{DateTimeOffset.Now:yyyy-MM-dd HH:mm:ss.fff zzz} [{logLevel}] {message}";
                if (exception != null)
                {
                    line += $" :: {exception}";
                }
                line += Environment.NewLine;

                File.AppendAllText(_logPath, line);
            }
        }
        catch
        {
            // Swallow logging errors to avoid crashing the service.
        }
    }

    private void EnsureDirectory()
    {
        var dir = Path.GetDirectoryName(_logPath);
        if (!string.IsNullOrWhiteSpace(dir))
        {
            Directory.CreateDirectory(dir);
        }
    }

    private void RollIfNeeded()
    {
        if (_maxBytes <= 0)
        {
            return;
        }

        var info = new FileInfo(_logPath);
        if (!info.Exists || info.Length < _maxBytes)
        {
            return;
        }

        if (_retainedFiles <= 0)
        {
            File.WriteAllText(_logPath, string.Empty);
            return;
        }

        for (var i = _retainedFiles - 1; i >= 1; i--)
        {
            var source = $"{_logPath}.{i}";
            var dest = $"{_logPath}.{i + 1}";
            if (File.Exists(dest))
            {
                File.Delete(dest);
            }
            if (File.Exists(source))
            {
                File.Move(source, dest);
            }
        }

        var rolled = $"{_logPath}.1";
        if (File.Exists(rolled))
        {
            File.Delete(rolled);
        }
        File.Move(_logPath, rolled);
    }

    private sealed class NullScope : IDisposable
    {
        public static readonly NullScope Instance = new();
        public void Dispose() { }
    }
}
