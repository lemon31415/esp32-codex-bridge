using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;

class Program
{
    const string PY = @"C:\Users\YOURNAME\AppData\Local\Programs\Python\Python312\python.exe";
    const string SCRIPT = @"D:\CodexWorkspace\esp32-codex-bridge\proto\ws_shim.py";
    const string LOG = @"D:\CodexWorkspace\esp32-codex-bridge\proto\bridge-stderr.log";

    static string Q(string s)
    {
        if (s.Length == 0) return "\"\"";
        if (s.IndexOf(' ') < 0 && s.IndexOf('"') < 0) return s;
        return "\"" + s.Replace("\"", "\\\"") + "\"";
    }

    static void Main(string[] args)
    {
        var sb = new StringBuilder();
        sb.Append("\"").Append(SCRIPT).Append("\"");
        foreach (var a in args) sb.Append(' ').Append(Q(a));

        var psi = new ProcessStartInfo(PY, sb.ToString());
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;
        psi.RedirectStandardInput = true;
        psi.RedirectStandardOutput = true;
        psi.RedirectStandardError = true;

        Process p;
        try { p = Process.Start(psi); }
        catch (Exception e)
        {
            try { File.AppendAllText(LOG, "spawn failed: " + e.Message + "\n"); } catch { }
            Environment.Exit(3);
            return;
        }

        var t1 = new Thread(() => PumpIn(p)); t1.IsBackground = true; t1.Start();
        var t2 = new Thread(() => PumpOut(p)); t2.IsBackground = true; t2.Start();
        var t3 = new Thread(() => PumpErr(p)); t3.IsBackground = true; t3.Start();

        p.WaitForExit();
        Environment.Exit(p.ExitCode);
    }

    static void PumpIn(Process p)
    {
        try
        {
            var src = Console.OpenStandardInput();
            var dst = p.StandardInput.BaseStream;
            var buf = new byte[8192];
            int n;
            while ((n = src.Read(buf, 0, buf.Length)) > 0) { dst.Write(buf, 0, n); dst.Flush(); }
        }
        catch { }
        try { p.StandardInput.Close(); } catch { }
    }

    static void PumpOut(Process p)
    {
        try
        {
            var src = p.StandardOutput.BaseStream;
            var dst = Console.OpenStandardOutput();
            var buf = new byte[8192];
            int n;
            while ((n = src.Read(buf, 0, buf.Length)) > 0) { dst.Write(buf, 0, n); dst.Flush(); }
        }
        catch { }
    }

    static void PumpErr(Process p)
    {
        try
        {
            string line;
            while ((line = p.StandardError.ReadLine()) != null)
                File.AppendAllText(LOG, line + "\n");
        }
        catch { }
    }
}
