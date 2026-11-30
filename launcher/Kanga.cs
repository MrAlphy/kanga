// Kanga.exe - portable launcher (C# 5, builds with the csc.exe that ships with Windows).
//
// On the drive:  starts the embedded Python (app\runtime\pythonw.exe -m kanga) with
//                KANGA_ROOT = the drive folder, so nothing is installed on the host.
//                The first time it runs on a PC it also leaves a "Kanga" shortcut on
//                the desktop (one-time; deleting the shortcut is respected).
// On the desktop (the small local copy behind that shortcut):
//                finds the Kanga drive under whatever letter it got today and starts
//                it, or asks the user to plug it in.
//
//   csc /nologo /target:winexe /win32icon:assets\icon.ico /reference:System.Windows.Forms.dll
//       /out:Kanga.exe launcher\Kanga.cs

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
    private const string HealthUrl = "http://127.0.0.1:8300/api/health";

    [STAThread]
    private static int Main(string[] args)
    {
        string here = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string root = FindRootNear(here);

        if (root == null)
        {
            // We are the desktop copy: look for the drive.
            string drive = FindKangaDrive();
            if (drive == null)
            {
                MessageBox.Show(
                    "Kanga belleği bulunamadı. Belleği takıp tekrar deneyin.\n\n" +
                    "The Kanga drive was not found. Plug it in and try again.",
                    "Kanga", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return 3;
            }
            var start = new ProcessStartInfo(Path.Combine(drive, "Kanga.exe"), string.Join(" ", args));
            start.UseShellExecute = false;
            start.WorkingDirectory = drive;
            Process.Start(start);
            return 0;
        }

        bool console = Array.Exists(args, a => a == "--console" || a == "doctor" || a == "serve");
        if (!console)
        {
            try { EnsureDesktopShortcut(Path.Combine(root, "Kanga.exe")); } catch { /* never block the start */ }
            if (Answers(HealthUrl))
            {
                Process.Start(new ProcessStartInfo("http://127.0.0.1:8300") { UseShellExecute = true });
                return 0;
            }
        }
        return StartKanga(root, args, console);
    }

    /// <summary>The folder that holds app\runtime - the exe's own folder, or legacy Kanga\.</summary>
    private static string FindRootNear(string dir)
    {
        // "D:" alone means "the current folder on D:" - always use "D:\" for a drive root.
        if (dir.Length == 2 && dir[1] == ':') dir += "\\";
        if (File.Exists(Path.Combine(dir, @"app\runtime\pythonw.exe"))) return dir;
        string nested = Path.Combine(dir, "Kanga");
        if (File.Exists(Path.Combine(nested, @"app\runtime\pythonw.exe"))) return nested;
        return null;
    }

    private static string FindKangaDrive()
    {
        foreach (DriveInfo drive in DriveInfo.GetDrives())
        {
            try
            {
                if (!drive.IsReady || drive.DriveType == DriveType.CDRom) continue;
                string found = FindRootNear(drive.RootDirectory.FullName.TrimEnd('\\'));
                if (found != null && File.Exists(Path.Combine(found, "Kanga.exe"))) return found;
            }
            catch { /* unreadable drive */ }
        }
        return null;
    }

    private static int StartKanga(string root, string[] args, bool console)
    {
        string runtime = Path.Combine(root, @"app\runtime");
        var start = new ProcessStartInfo
        {
            FileName = Path.Combine(runtime, console ? "python.exe" : "pythonw.exe"),
            Arguments = "-m kanga " + string.Join(" ", args),
            WorkingDirectory = Path.Combine(root, "app"),
            UseShellExecute = false,
            CreateNoWindow = !console,
        };
        string tmp = Path.Combine(root, @"data\tmp");
        Directory.CreateDirectory(tmp);
        start.EnvironmentVariables["KANGA_ROOT"] = root;
        start.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
        start.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";
        start.EnvironmentVariables["TEMP"] = tmp;
        start.EnvironmentVariables["TMP"] = tmp;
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
            MessageBox.Show("Kanga could not start:\n" + error.Message, "Kanga", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        return 0;
    }

    /// <summary>
    /// Once per computer: copy this small launcher to %LOCALAPPDATA%\Kanga and put a
    /// "Kanga" shortcut on the desktop. The copy finds the drive by itself, so the
    /// shortcut keeps working when Windows assigns a different drive letter.
    /// </summary>
    private static void EnsureDesktopShortcut(string driveExe)
    {
        string home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Kanga");
        Directory.CreateDirectory(home);
        string localExe = Path.Combine(home, "Kanga.exe");
        var source = new FileInfo(driveExe);
        var local = new FileInfo(localExe);
        if (!local.Exists || local.Length != source.Length || local.LastWriteTimeUtc < source.LastWriteTimeUtc)
            File.Copy(driveExe, localExe, true);

        string marker = Path.Combine(home, "shortcut-created");
        if (File.Exists(marker)) return;  // the user may have deleted it on purpose

        string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
        string link = Path.Combine(desktop, "Kanga.lnk");
        Type shellType = Type.GetTypeFromProgID("WScript.Shell");
        object shell = Activator.CreateInstance(shellType);
        object shortcut = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { link });
        Type t = shortcut.GetType();
        t.InvokeMember("TargetPath", BindingFlags.SetProperty, null, shortcut, new object[] { localExe });
        t.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, shortcut, new object[] { home });
        t.InvokeMember("IconLocation", BindingFlags.SetProperty, null, shortcut, new object[] { localExe + ",0" });
        t.InvokeMember("Description", BindingFlags.SetProperty, null, shortcut, new object[] { "Kanga - cebindeki yapay zekâ stüdyosu" });
        t.InvokeMember("Save", BindingFlags.InvokeMethod, null, shortcut, null);
        File.WriteAllText(marker, DateTime.Now.ToString("s"));
    }

    private static bool Answers(string url)
    {
        try
        {
            var request = (HttpWebRequest)WebRequest.Create(url);
            request.Timeout = 800;
            using (var response = (HttpWebResponse)request.GetResponse())
                return response.StatusCode == HttpStatusCode.OK;
        }
        catch { return false; }
    }
}
