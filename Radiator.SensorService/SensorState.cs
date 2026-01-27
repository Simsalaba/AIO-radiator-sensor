namespace Radiator.SensorService;

public sealed class SensorState
{
    private readonly object _lock = new();
    private string? _radiator;
    private string? _intake;
    private string? _room;
    private DateTimeOffset? _radiatorUpdatedUtc;
    private DateTimeOffset? _intakeUpdatedUtc;
    private DateTimeOffset? _roomUpdatedUtc;
    private DateTimeOffset? _radiatorWrittenUtc;
    private DateTimeOffset? _intakeWrittenUtc;
    private DateTimeOffset? _roomWrittenUtc;

    public void UpdateRadiator(string value)
    {
        lock (_lock)
        {
            _radiator = value;
            _radiatorUpdatedUtc = DateTimeOffset.UtcNow;
        }
    }

    public void UpdateIntake(string value)
    {
        lock (_lock)
        {
            _intake = value;
            _intakeUpdatedUtc = DateTimeOffset.UtcNow;
        }
    }

    public void UpdateRoom(string value)
    {
        lock (_lock)
        {
            _room = value;
            _roomUpdatedUtc = DateTimeOffset.UtcNow;
        }
    }

    public void MarkRadiatorWritten()
    {
        lock (_lock)
        {
            _radiatorWrittenUtc = DateTimeOffset.UtcNow;
        }
    }

    public void MarkIntakeWritten()
    {
        lock (_lock)
        {
            _intakeWrittenUtc = DateTimeOffset.UtcNow;
        }
    }

    public void MarkRoomWritten()
    {
        lock (_lock)
        {
            _roomWrittenUtc = DateTimeOffset.UtcNow;
        }
    }

    public SensorSnapshot Snapshot()
    {
        lock (_lock)
        {
            return new SensorSnapshot(
                _radiator,
                _intake,
                _room,
                _radiatorUpdatedUtc,
                _intakeUpdatedUtc,
                _roomUpdatedUtc,
                _radiatorWrittenUtc,
                _intakeWrittenUtc,
                _roomWrittenUtc);
        }
    }
}

public readonly record struct SensorSnapshot(
    string? Radiator,
    string? Intake,
    string? Room,
    DateTimeOffset? RadiatorUpdatedUtc,
    DateTimeOffset? IntakeUpdatedUtc,
    DateTimeOffset? RoomUpdatedUtc,
    DateTimeOffset? RadiatorWrittenUtc,
    DateTimeOffset? IntakeWrittenUtc,
    DateTimeOffset? RoomWrittenUtc);
