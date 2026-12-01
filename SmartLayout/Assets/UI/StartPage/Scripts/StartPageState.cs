using System;

public enum StartPageState
{
    Initializing,
    SignedOut,
    Ready,
    Offline,
    Loading,
    Error
}

[Serializable]
public sealed class StartPageHealthResponse
{
    public string status;
    public float uptime;
    public long timestamp;
}

[Serializable]
public sealed class StartPageUser
{
    public string id;
    public string username;
    public string email;
}

[Serializable]
public sealed class StartPageAuthResponse
{
    public string token;
    public StartPageUser user;
}

[Serializable]
public sealed class StartPageMeResponse
{
    public StartPageUser user;
}

[Serializable]
public sealed class StartPageRoom
{
    public string id;
    public string name;
    public string scene_id;
    public string scene_name;
    public string created_by;
    public bool is_active;
    public bool is_system;
    public bool scene_is_system;
    public int online_count;
    public string created_at;
    public string updated_at;
}

[Serializable]
public sealed class StartPageRoomListResponse
{
    public StartPageRoom[] data;
}

[Serializable]
public sealed class StartPageLoginRequest
{
    public string identifier;
    public string password;
}

[Serializable]
public sealed class StartPageRegisterRequest
{
    public string username;
    public string email;
    public string password;
}

[Serializable]
internal sealed class StartPageErrorResponse
{
    public string detail;
}

public sealed class StartPageResult<T>
{
    public bool IsSuccess { get; private set; }
    public bool IsUnauthorized => StatusCode == 401;
    public long StatusCode { get; private set; }
    public string Error { get; private set; }
    public T Value { get; private set; }

    public static StartPageResult<T> Success(T value, long statusCode = 200)
    {
        return new StartPageResult<T>
        {
            IsSuccess = true,
            StatusCode = statusCode,
            Value = value
        };
    }

    public static StartPageResult<T> Failure(string error, long statusCode = 0)
    {
        return new StartPageResult<T>
        {
            IsSuccess = false,
            StatusCode = statusCode,
            Error = string.IsNullOrWhiteSpace(error) ? "请求失败" : error
        };
    }
}
