using System;
using System.Collections.Generic;
using System.Linq;

public sealed class StartPageViewModel
{
    private readonly List<StartPageRoom> rooms = new List<StartPageRoom>();

    public StartPageState State { get; private set; } = StartPageState.Initializing;
    public StartPageUser User { get; private set; }
    public IReadOnlyList<StartPageRoom> Rooms => rooms;
    public StartPageRoom SelectedRoom { get; private set; }
    public bool IsBusy { get; private set; }
    public bool IsAuthenticated => User != null && !string.IsNullOrEmpty(StartPageSession.Token);
    public bool IsOnline { get; private set; }
    public string StatusMessage { get; private set; } = "正在连接服务器…";

    public event Action Changed;

    public bool TryBeginOperation(string statusMessage)
    {
        if (IsBusy) return false;
        IsBusy = true;
        State = StartPageState.Loading;
        StatusMessage = statusMessage;
        Changed?.Invoke();
        return true;
    }

    public void EndOperation()
    {
        IsBusy = false;
        State = IsOnline
            ? (IsAuthenticated ? StartPageState.Ready : StartPageState.SignedOut)
            : StartPageState.Offline;
        Changed?.Invoke();
    }

    public void SetConnection(bool online, string message)
    {
        IsOnline = online;
        StatusMessage = message;
        State = online
            ? (IsAuthenticated ? StartPageState.Ready : StartPageState.SignedOut)
            : StartPageState.Offline;
        Changed?.Invoke();
    }

    public void SetUser(StartPageUser user)
    {
        User = user;
        State = user == null ? StartPageState.SignedOut : StartPageState.Ready;
        Changed?.Invoke();
    }

    public void SetRooms(IEnumerable<StartPageRoom> values)
    {
        rooms.Clear();
        if (values != null) rooms.AddRange(values.Where(room => room != null && room.is_active));
        if (SelectedRoom != null)
            SelectedRoom = rooms.FirstOrDefault(room => room.id == SelectedRoom.id);
        Changed?.Invoke();
    }

    public void SelectRoom(string roomId)
    {
        SelectedRoom = rooms.FirstOrDefault(room => room.id == roomId);
        Changed?.Invoke();
    }

    public void SetError(string message)
    {
        IsBusy = false;
        State = StartPageState.Error;
        StatusMessage = message;
        Changed?.Invoke();
    }
}
