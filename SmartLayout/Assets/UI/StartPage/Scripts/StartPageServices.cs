using System;
using System.Text;
using System.Threading;
using Cysharp.Threading.Tasks;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.XR;

public sealed class StartPageApiService
{
    private const int RequestTimeoutSeconds = 12;

    public async UniTask<StartPageResult<StartPageHealthResponse>> HealthAsync(CancellationToken token)
    {
        var result = await GetAsync<StartPageHealthResponse>("/api/health", false, token);
        // A gateway can return a single transient 502 while the API is healthy.
        // Retry only this safe, idempotent health check; asset errors remain visible.
        if (!token.IsCancellationRequested && (result.StatusCode == 502 || result.StatusCode == 503 || result.StatusCode == 504))
        {
            await UniTask.Delay(300);
            if (!token.IsCancellationRequested)
                result = await GetAsync<StartPageHealthResponse>("/api/health", false, token);
        }
        return result;
    }

    public UniTask<StartPageResult<StartPageMeResponse>> MeAsync(CancellationToken token)
    {
        return GetAsync<StartPageMeResponse>("/api/auth/me", true, token);
    }

    public UniTask<StartPageResult<StartPageRoomListResponse>> RoomsAsync(CancellationToken token)
    {
        return GetAsync<StartPageRoomListResponse>("/api/rooms", true, token);
    }

    public UniTask<StartPageResult<StartPageAuthResponse>> LoginAsync(
        string identifier,
        string password,
        CancellationToken token)
    {
        var body = new StartPageLoginRequest { identifier = identifier, password = password };
        return SendJsonAsync<StartPageAuthResponse>("/api/auth/login", "POST", body, false, token);
    }

    public UniTask<StartPageResult<StartPageAuthResponse>> RegisterAsync(
        string username,
        string email,
        string password,
        CancellationToken token)
    {
        var body = new StartPageRegisterRequest { username = username, email = email, password = password };
        return SendJsonAsync<StartPageAuthResponse>("/api/auth/register", "POST", body, false, token);
    }

    private async UniTask<StartPageResult<T>> GetAsync<T>(
        string path,
        bool authorized,
        CancellationToken token)
    {
        using var request = UnityWebRequest.Get(BuildUrl(path));
        return await SendAsync<T>(request, authorized, token);
    }

    private async UniTask<StartPageResult<T>> SendJsonAsync<T>(
        string path,
        string method,
        object body,
        bool authorized,
        CancellationToken token)
    {
        using var request = new UnityWebRequest(BuildUrl(path), method)
        {
            uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(JsonUtility.ToJson(body))),
            downloadHandler = new DownloadHandlerBuffer()
        };
        request.SetRequestHeader("Content-Type", "application/json");
        return await SendAsync<T>(request, authorized, token);
    }

    private static async UniTask<StartPageResult<T>> SendAsync<T>(
        UnityWebRequest request,
        bool authorized,
        CancellationToken token)
    {
        request.timeout = RequestTimeoutSeconds;
        if (authorized && !string.IsNullOrWhiteSpace(StartPageSession.Token))
            request.SetRequestHeader("Authorization", "Bearer " + StartPageSession.Token);

        try
        {
            using (token.Register(request.Abort))
                await request.SendWebRequest();
        }
        catch (OperationCanceledException)
        {
            return StartPageResult<T>.Failure("请求已取消");
        }
        catch (Exception exception)
        {
            if (request.responseCode != 0)
                return StartPageResult<T>.Failure(ReadError(request), request.responseCode);
            return StartPageResult<T>.Failure("无法连接服务器：" + exception.Message);
        }

        if (request.result != UnityWebRequest.Result.Success)
            return StartPageResult<T>.Failure(ReadError(request), request.responseCode);

        try
        {
            var value = JsonUtility.FromJson<T>(request.downloadHandler.text);
            return value == null
                ? StartPageResult<T>.Failure("服务器返回了空数据", request.responseCode)
                : StartPageResult<T>.Success(value, request.responseCode);
        }
        catch (Exception exception)
        {
            return StartPageResult<T>.Failure("服务器数据格式无效：" + exception.Message, request.responseCode);
        }
    }

    private static string BuildUrl(string path)
    {
        return StartPageSession.ServerUrl + path;
    }

    private static string ReadError(UnityWebRequest request)
    {
        var text = request.downloadHandler?.text;
        if (!string.IsNullOrWhiteSpace(text))
        {
            try
            {
                var response = JsonUtility.FromJson<StartPageErrorResponse>(text);
                if (!string.IsNullOrWhiteSpace(response?.detail)) return response.detail;
            }
            catch
            {
                // Fall back to the transport error below.
            }
        }

        if (request.responseCode == 0)
            return request.error != null && request.error.IndexOf("timed out", StringComparison.OrdinalIgnoreCase) >= 0
                ? "连接服务器超时"
                : "服务器不可达，请检查地址和后端状态";
        return $"请求失败（HTTP {request.responseCode}）：{request.error}";
    }
}

public static class StartPageXrStatus
{
    public static bool IsHeadsetAvailable(out string description)
    {
        var devices = new System.Collections.Generic.List<InputDevice>();
        InputDevices.GetDevicesWithCharacteristics(InputDeviceCharacteristics.HeadMounted, devices);
        if (XRSettings.isDeviceActive || devices.Count > 0)
        {
            var name = !string.IsNullOrWhiteSpace(XRSettings.loadedDeviceName)
                ? XRSettings.loadedDeviceName
                : (devices.Count > 0 ? devices[0].name : "XR 头显");
            description = "已检测到 " + name;
            return true;
        }

        description = "未检测到头显，可先用桌面 Game 视图预览";
        return false;
    }
}
