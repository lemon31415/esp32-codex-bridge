using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Management;
using System.Net.WebSockets;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;

class Program
{
    static string ROOT;
    static string REAL;
    static string HUB;
    static string TOKEN_FILE;
    static string LOG;

    const string DEFAULT_REAL = @"C:\Users\YOURNAME\AppData\Local\OpenAI\Codex\bin\xxxxxxxxxxxx\codex.exe";
    static readonly string[] ONESHOT = { "--print-startup-config", "--version", "-V", "--help", "-h" };

    static void Main(string[] args)
    {
        ROOT = Path.GetDirectoryName(Path.GetDirectoryName(Path.GetFullPath(System.Reflection.Assembly.GetExecutingAssembly().Location)));
        HUB = "ws://127.0.0.1:49880";
        string tokenRel = "config/hub.token";
        string logRel = "proto/bridge.log";
        string cfgReal = null;
        bool autoCore = true;

        try
        {
            string cfg = Path.Combine(ROOT, "config", "bridge.local.json");
            if (File.Exists(cfg))
            {
                string text = File.ReadAllText(cfg);
                string v;
                v = Grab(text, "hub_url"); if (v != null && v.Length > 0) HUB = v;
                v = Grab(text, "token_file"); if (v != null && v.Length > 0) tokenRel = v;
                v = Grab(text, "log_file"); if (v != null && v.Length > 0) logRel = v;
                v = Grab(text, "codex_exe"); if (v != null && v.Length > 0 && !v.StartsWith("<")) cfgReal = v;
                v = GrabBool(text, "auto_core"); if (v != null) autoCore = v == "true";
            }
        }
        catch { }

        TOKEN_FILE = Path.IsPathRooted(tokenRel) ? tokenRel : Path.Combine(ROOT, tokenRel);
        LOG = Path.IsPathRooted(logRel) ? logRel : Path.Combine(ROOT, logRel);

        REAL = ResolveReal(autoCore, cfgReal);

        bool runServer = false;
        bool oneshot = false;
        bool startupPhase = false;
        foreach (var a in args)
        {
            if (a == "app-server") runServer = true;
            foreach (var o in ONESHOT) if (a == o) oneshot = true;
            // --startup-oauth serves startup requirements / config-server OAuth over stdio.
            // That phase expects a direct stdio core and answers configRequirements/read
            // before initialize, so it must never be routed through the shared WS hub.
            if (a == "--startup-oauth") startupPhase = true;
        }

        if (!runServer || oneshot || startupPhase)
        {
            Log("passthrough -> native[" + Ver(REAL) + "]: " + string.Join(" ", args));
            Environment.Exit(RunNative(args));
            return;
        }

        Log("core resolved: " + REAL + " | args: " + string.Join(" ", args));

        try
        {
            Relay(args).GetAwaiter().GetResult();
        }
        catch (Exception ex)
        {
            Log("relay failed: " + ex.Message + " -> native fallback");
            Environment.Exit(RunNative(args));
        }
    }

    // ---- core resolution ---------------------------------------------------

    // The desktop (MSIX) ships the exact core it speaks to. Bridging to any other
    // core build breaks the startup policy/requirements RPC ("cannot load
    // organization settings"), so always prefer the core that ships next to the
    // desktop executable that spawned us.
    static string ResolveReal(bool autoCore, string cfgReal)
    {
        if (!autoCore)
        {
            if (cfgReal != null && File.Exists(cfgReal)) return cfgReal;
            if (File.Exists(DEFAULT_REAL)) return DEFAULT_REAL;
            return cfgReal == null ? DEFAULT_REAL : cfgReal;
        }

        string fromParent = CoreFromParent();
        if (fromParent != null) return fromParent;

        if (cfgReal != null && File.Exists(cfgReal) && !SamePath(cfgReal, DEFAULT_REAL)) return cfgReal;
        if (File.Exists(DEFAULT_REAL)) return DEFAULT_REAL;
        return cfgReal == null ? DEFAULT_REAL : cfgReal;
    }

    static string CoreFromParent()
    {
        try
        {
            int pid = Process.GetCurrentProcess().Id;
            int ppid = 0;
            using (var searcher = new ManagementObjectSearcher("SELECT ParentProcessId FROM Win32_Process WHERE ProcessId=" + pid))
            {
                foreach (ManagementObject mo in searcher.Get())
                {
                    ppid = Convert.ToInt32(mo["ParentProcessId"]);
                    break;
                }
            }
            if (ppid <= 0) return null;
            using (var parent = Process.GetProcessById(ppid))
            {
                string exe = null;
                try { exe = parent.MainModule.FileName; } catch { }
                if (exe == null) return null;
                string core = Path.Combine(Path.GetDirectoryName(exe), "resources", "codex.exe");
                if (File.Exists(core)) return core;
            }
        }
        catch { }
        return null;
    }

    static bool SamePath(string a, string b)
    {
        try
        {
            return string.Equals(Path.GetFullPath(a).TrimEnd('\\'), Path.GetFullPath(b).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase);
        }
        catch
        {
            return string.Equals(a, b, StringComparison.OrdinalIgnoreCase);
        }
    }

    static string Ver(string exe)
    {
        try
        {
            var vi = FileVersionInfo.GetVersionInfo(exe);
            string v = vi.FileVersion;
            if (v != null && v.Length > 0) return v;
            var fi = new FileInfo(exe);
            return "size=" + fi.Length;
        }
        catch { return "?"; }
    }

    static string Q(string s)
    {
        if (s.Length == 0) return "\"\"";
        if (s.IndexOf(' ') >= 0 || s.IndexOf('"') >= 0) return "\"" + s.Replace("\"", "\\\"") + "\"";
        return s;
    }

    static string JoinArgs(IEnumerable<string> a)
    {
        var sb = new StringBuilder();
        foreach (var x in a) { if (sb.Length > 0) sb.Append(' '); sb.Append(Q(x)); }
        return sb.ToString();
    }

    static string Grab(string json, string key)
    {
        var m = Regex.Match(json, "\"" + key + "\"\\s*:\\s*\"([^\"]*)\"");
        return m.Success ? m.Groups[1].Value : null;
    }

    static string GrabBool(string json, string key)
    {
        var m = Regex.Match(json, "\"" + key + "\"\\s*:\\s*(true|false)");
        return m.Success ? m.Groups[1].Value : null;
    }

    const long LOG_MAX_BYTES = 2 * 1024 * 1024;

    static void Log(string msg)
    {
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(LOG));
            var fi = new FileInfo(LOG);
            if (fi.Exists && fi.Length > LOG_MAX_BYTES)
            {
                try { if (File.Exists(LOG + ".1")) File.Delete(LOG + ".1"); } catch { }
                try { File.Move(LOG, LOG + ".1"); } catch { }
            }
            if (msg.Length > 400) msg = msg.Substring(0, 400) + "...";
            File.AppendAllText(LOG, DateTime.Now.ToString("HH:mm:ss") + " " + msg + "\n");
        }
        catch { }
    }

    static void Tap(string dir, byte[] payload)
    {
        // 默认关闭；排查时 set CODEXBRIDGE_TAP=1 再启动桌面版即可落盘报文
        if (Environment.GetEnvironmentVariable("CODEXBRIDGE_TAP") != "1") return;
        try
        {
            string tapFile = Path.Combine(Path.GetDirectoryName(LOG), "bridge.tap.log");
            var fi = new FileInfo(tapFile);
            if (fi.Exists && fi.Length > 4 * 1024 * 1024) { try { File.Delete(tapFile + ".1"); } catch { } try { File.Move(tapFile, tapFile + ".1"); } catch { } }
            string text = Encoding.UTF8.GetString(payload);
            if (text.Length > 600) text = text.Substring(0, 600) + "...";
            File.AppendAllText(tapFile, DateTime.Now.ToString("HH:mm:ss.fff") + " " + dir + " " + text.Replace("\n", " ") + "\n");
        }
        catch { }
    }

    static int RunNative(string[] args)
    {
        try
        {
            var psi = new ProcessStartInfo(REAL, JoinArgs(args));
            psi.UseShellExecute = false;
            var p = Process.Start(psi);
            p.WaitForExit();
            return p.ExitCode;
        }
        catch (Exception ex)
        {
            Log("native spawn failed: " + ex.Message);
            return 3;
        }
    }

    static Uri HubUri()
    {
        try { return new Uri(HUB); }
        catch { return null; }
    }

    static bool PortOpen()
    {
        try
        {
            var uri = HubUri();
            if (uri == null) return false;
            using (var c = new System.Net.Sockets.TcpClient())
            {
                var t = c.ConnectAsync(uri.Host, uri.Port);
                if (!t.Wait(400)) return false;
                return c.Connected;
            }
        }
        catch { return false; }
    }

    static int HubPid(int port)
    {
        try
        {
            var psi = new ProcessStartInfo("netstat", "-ano");
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardOutput = true;
            var p = Process.Start(psi);
            string text = p.StandardOutput.ReadToEnd();
            p.WaitForExit(5000);
            foreach (var raw in text.Split('\n'))
            {
                var line = raw.Trim();
                if (line.Length == 0) continue;
                var f = Regex.Split(line, "\\s+");
                if (f.Length < 5) continue;
                if (!f[1].EndsWith(":" + port)) continue;
                if (!f[3].Equals("LISTENING", StringComparison.OrdinalIgnoreCase)) continue;
                int pid;
                if (int.TryParse(f[4], out pid)) return pid;
            }
        }
        catch { }
        return 0;
    }

    static string StateFile()
    {
        return Path.Combine(ROOT, "config", "hub.core.txt");
    }

    // Every desktop auto-update brings a new core build. If a hub process from an
    // older core is still listening, the new desktop speaks the new protocol to it
    // and hangs on the startup check. Verify and recycle it here.
    static void EnsureHubMatchesCore()
    {
        if (!PortOpen()) return;
        var uri = HubUri();
        if (uri == null) return;
        int pid = HubPid(uri.Port);
        if (pid <= 0) return;

        string recorded = null;
        try
        {
            if (File.Exists(StateFile())) recorded = File.ReadAllText(StateFile()).Trim();
        }
        catch { }

        bool looksLikeCore = false;
        try
        {
            using (var p = Process.GetProcessById(pid))
            {
                looksLikeCore = p.ProcessName.IndexOf("codex", StringComparison.OrdinalIgnoreCase) >= 0;
            }
        }
        catch { }

        if (!looksLikeCore) return;
        if (recorded == null) return;
        if (SamePath(recorded, REAL)) return;

        Log("stale hub pid=" + pid + " core=" + recorded + " -> restarting with " + REAL);
        for (int attempt = 0; attempt < 2; attempt++)
        {
            try
            {
                using (var p = Process.GetProcessById(pid)) { p.Kill(); p.WaitForExit(6000); }
            }
            catch (Exception ex) { Log("hub kill failed: " + ex.Message); }

            for (int i = 0; i < 40 && PortOpen(); i++) Thread.Sleep(150);
            if (!PortOpen()) return;
        }
    }

    static void StartHub(string[] args)
    {
        var ov = new List<string>();
        for (int i = 0; i < args.Length; i++)
            if (args[i] == "-c" && i + 1 < args.Length) { ov.Add("-c"); ov.Add(args[i + 1]); i++; }

        var all = new List<string> { "app-server", "--listen", HUB, "--ws-auth", "capability-token", "--ws-token-file", TOKEN_FILE };
        all.AddRange(ov);

        var psi = new ProcessStartInfo(REAL, JoinArgs(all));
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;
        psi.RedirectStandardInput = true;
        psi.RedirectStandardOutput = true;
        psi.RedirectStandardError = true;
        Log("starting hub: " + REAL);
        Process.Start(psi);

        try
        {
            File.WriteAllText(StateFile(), REAL);
        }
        catch { }
    }

    static async Task Relay(string[] args)
    {
        EnsureHubMatchesCore();
        if (!PortOpen())
        {
            StartHub(args);
            for (int i = 0; i < 60 && !PortOpen(); i++) await Task.Delay(200);
        }
        if (!PortOpen()) throw new Exception("hub unreachable");

        string token = "";
        try { if (File.Exists(TOKEN_FILE)) token = File.ReadAllText(TOKEN_FILE).Trim(); } catch { }

        using (var ws = new ClientWebSocket())
        {
            if (token.Length > 0) ws.Options.SetRequestHeader("Authorization", "Bearer " + token);
            using (var cts = new CancellationTokenSource(4000))
                await ws.ConnectAsync(HubUri(), cts.Token);
            Log("relay connected");

            var stdinPump = Task.Run(async () =>
            {
                var input = Console.OpenStandardInput();
                var buf = new byte[8192];
                var acc = new MemoryStream();
                try
                {
                    int n;
                    while ((n = input.Read(buf, 0, buf.Length)) > 0)
                    {
                        for (int i = 0; i < n; i++)
                        {
                            if (buf[i] == (byte)'\n')
                            {
                                if (acc.Length > 0)
                                {
                                    var line = acc.ToArray();
                                    acc.SetLength(0);
                                    Tap("S>", line);
                                    await ws.SendAsync(new ArraySegment<byte>(line), WebSocketMessageType.Text, true, CancellationToken.None);
                                }
                            }
                            else acc.WriteByte(buf[i]);
                        }
                    }
                }
                catch { }
            });

            var stdout = Console.OpenStandardOutput();
            var rbuf = new byte[65536];
            var msg = new MemoryStream();
            while (ws.State == WebSocketState.Open)
            {
                WebSocketReceiveResult res;
                try { res = await ws.ReceiveAsync(new ArraySegment<byte>(rbuf), CancellationToken.None); }
                catch { break; }
                if (res.MessageType == WebSocketMessageType.Close) break;
                msg.Write(rbuf, 0, res.Count);
                if (res.EndOfMessage)
                {
                    var bytes = msg.ToArray();
                    msg.SetLength(0);
                    Tap("R<", bytes);
                    stdout.Write(bytes, 0, bytes.Length);
                    stdout.WriteByte((byte)'\n');
                    stdout.Flush();
                }
            }
        }
    }
}
