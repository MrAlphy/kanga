// Kanga.exe - portable launcher.
//
// Lives in the root of the drive next to app/, models/ and data/. It starts the
// embedded Python (app\runtime\pythonw.exe -m kanga) with KANGA_ROOT pointing at
// its own folder, so nothing is installed or written on the host computer.
//
// Build (no SDK needed - csc ships with Windows 10/11):
//   %WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:winexe
//       /win32icon:assets\icon.ico /out:Kanga.exe launcher\Kanga.cs

using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Kanga")]
[assembly: AssemblyProduct("Kanga - portable private AI studio")]
[assembly: AssemblyVersion("0.9.0.0")]
[assembly: AssemblyFileVersion("0.9.0.0")]

internal static class Launcher
{
    [STAThread]
    private static int Main(string[] args)
    {
        string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string runtime = Path.Combine(root, @"app\runtime");
        string pythonw = Path.Combine(runtime, "pythonw.exe");
        string python = Path.Combine(runtime, "python.exe");
        bool console = Array.Exists(args, a => a == "--console" || a == "doctor" || a == "serve");

        if (!File.Exists(pythonw))
        {
            MessageBox.Show(
                "Kanga could not find its runtime:\n" + pythonw +
                "\n\nCopy the whole Kanga folder (Kanga.exe, app, models, data) to the drive.",
                "Kanga", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 2;
        }

        // Already running from this drive? Just bring it to the front.
        if (!console && Answers("http://127.0.0.1:8300/api/health"))
        {
            Process.Start(new ProcessStartInfo("http://127.0.0.1:8300") { UseShellExecute = true });
            return 0;
        }

        var start = new ProcessStartInfo
        {
            FileName = console ? python : pythonw,
            Arguments = "-m kanga " + string.Join(" ", args),
            WorkingDirectory = Path.Combine(root, "app"),
            UseShellExecute = false,
            CreateNoWindow = !console,
        };
        start.EnvironmentVariables["KANGA_ROOT"] = root;
        start.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
        start.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";
        start.EnvironmentVariables["TEMP"] = Path.Combine(root, @"data\tmp");
        start.EnvironmentVariables["TMP"] = Path.Combine(root, @"data\tmp");
        Directory.CreateDirectory(Path.Combine(root, @"data\tmp"));

        try
        {
            Process process = Process.Start(start);
            if (console && process != null)
            {
                process.WaitForExit();
                return process.ExitCode;
            }
        }
        catch (Exception error)
        {
            MessageBox.Show("Kanga could not start:\n" + error.Message, "Kanga",
                MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        return 0;
    }

    private static bool Answers(string url)
    {
        try
        {
            var request = (HttpWebRequest)WebRequest.Create(url);
            request.Timeout = 800;
            using (var response = (HttpWebResponse)request.GetResponse())
            {
                return response.StatusCode == HttpStatusCode.OK;
            }
        }
        catch
        {
            return false;
        }
    }
}
