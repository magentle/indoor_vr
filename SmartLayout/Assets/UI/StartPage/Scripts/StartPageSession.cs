using System;
using UnityEngine;

public static class StartPageSession
{
    public const string StartSceneName = "StartPage";
    public const string WorkSceneName = "WelcomeLobby";
    public const string DefaultServerUrl = "http://127.0.0.1:15005";

    private const string BackendUrlKey = "backend_url";
    private const string TokenKey = "auth_token";
    private const string UserKey = "start_page_user";

    private static StartPageRoom pendingRoom;
    private static string returnError;

    public static string ServerUrl
    {
        get => NormalizeServerUrl(PlayerPrefs.GetString(BackendUrlKey, DefaultServerUrl));
        set
        {
            PlayerPrefs.SetString(BackendUrlKey, NormalizeServerUrl(value));
            PlayerPrefs.Save();
        }
    }

    public static string Token
    {
        get => PlayerPrefs.GetString(TokenKey, string.Empty);
        set
        {
            if (string.IsNullOrEmpty(value)) PlayerPrefs.DeleteKey(TokenKey);
            else PlayerPrefs.SetString(TokenKey, value);
            PlayerPrefs.Save();
        }
    }

    public static StartPageUser LoadUser()
    {
        var json = PlayerPrefs.GetString(UserKey, string.Empty);
        if (string.IsNullOrWhiteSpace(json)) return null;
        try { return JsonUtility.FromJson<StartPageUser>(json); }
        catch { return null; }
    }

    public static void SaveUser(StartPageUser user)
    {
        if (user == null) PlayerPrefs.DeleteKey(UserKey);
        else PlayerPrefs.SetString(UserKey, JsonUtility.ToJson(user));
        PlayerPrefs.Save();
    }

    public static void SignOut()
    {
        Token = string.Empty;
        SaveUser(null);
        pendingRoom = null;
    }

    public static void PrepareRoom(StartPageRoom room)
    {
        pendingRoom = room;
    }

    public static bool TryGetPendingRoom(out StartPageRoom room)
    {
        room = pendingRoom;
        return room != null && !string.IsNullOrWhiteSpace(room.id);
    }

    public static void ClearPendingRoom()
    {
        pendingRoom = null;
    }

    public static void SetReturnError(string message)
    {
        returnError = message;
    }

    public static string ConsumeReturnError()
    {
        var value = returnError;
        returnError = null;
        return value;
    }

    public static string NormalizeServerUrl(string value)
    {
        var normalized = string.IsNullOrWhiteSpace(value) ? DefaultServerUrl : value.Trim().Replace('：', ':');
        if (!normalized.StartsWith("http://", StringComparison.OrdinalIgnoreCase)
            && !normalized.StartsWith("https://", StringComparison.OrdinalIgnoreCase))
            normalized = "http://" + normalized;
        // People commonly paste the planner URL; Unity needs the API origin.
        if (Uri.TryCreate(normalized, UriKind.Absolute, out var uri)
            && (uri.AbsolutePath.Equals("/planner", StringComparison.OrdinalIgnoreCase)
                || uri.AbsolutePath.Equals("/planner/", StringComparison.OrdinalIgnoreCase)))
            return uri.GetLeftPart(UriPartial.Authority).TrimEnd('/');
        return normalized.TrimEnd('/');
    }

    public static bool TryNormalizeServerUrl(string value, out string normalized)
    {
        normalized = NormalizeServerUrl(value);
        if (!Uri.TryCreate(normalized, UriKind.Absolute, out var uri)) return false;
        return (uri.Scheme == Uri.UriSchemeHttp || uri.Scheme == Uri.UriSchemeHttps)
            && !string.IsNullOrWhiteSpace(uri.Host)
            && uri.AbsolutePath == "/"
            && string.IsNullOrEmpty(uri.Query)
            && string.IsNullOrEmpty(uri.Fragment)
            && string.IsNullOrEmpty(uri.UserInfo);
    }
}
