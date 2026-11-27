using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace AetherMDForgeLauncher
{
    internal static class Program
    {
        private const string AppUserModelId = "Eloquent.AetherMDForge";

        [DllImport("shell32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern int SetCurrentProcessExplicitAppUserModelID(string appId);

        [STAThread]
        private static int Main(string[] args)
        {
            try
            {
                SetCurrentProcessExplicitAppUserModelID(AppUserModelId);
            }
            catch
            {
                // Non-fatal on older shells; app.py also applies AppUserModelID and relaunch properties.
            }

            string baseDir = Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory);
            string appPy = Path.Combine(baseDir, "app.py");
            if (!File.Exists(appPy))
            {
                MessageBox.Show(
                    "Could not locate app.py next to AetherMDForge.exe:\n" + appPy,
                    "Aether MD Forge",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error);
                return 1;
            }

            string pythonPath = FindPythonExecutable();
            if (string.IsNullOrEmpty(pythonPath))
            {
                MessageBox.Show(
                    "Could not find pythonw.exe or python.exe on PATH or standard install folders.",
                    "Aether MD Forge",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error);
                return 1;
            }

            var argParts = new List<string> { "-B", QuoteArg(appPy) };
            foreach (string arg in args)
            {
                argParts.Add(QuoteArg(arg));
            }

            bool isConsolePython = Path.GetFileName(pythonPath).Equals("python.exe", StringComparison.OrdinalIgnoreCase);
            var psi = new ProcessStartInfo
            {
                FileName = pythonPath,
                Arguments = string.Join(" ", argParts.ToArray()),
                WorkingDirectory = baseDir,
                UseShellExecute = false,
                CreateNoWindow = isConsolePython
            };

            try
            {
                Process.Start(psi);
                return 0;
            }
            catch (Exception ex)
            {
                MessageBox.Show(
                    "Failed to start Aether MD Forge:\n" + ex.Message,
                    "Aether MD Forge",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error);
                return 1;
            }
        }

        private static string QuoteArg(string value)
        {
            if (string.IsNullOrEmpty(value))
            {
                return "\"\"";
            }
            if (value.IndexOfAny(new[] { ' ', '\t', '"' }) < 0)
            {
                return value;
            }
            return "\"" + value.Replace("\"", "\\\"") + "\"";
        }

        private static string FindPythonExecutable()
        {
            string onPath = FindOnPath("pythonw.exe");
            if (!string.IsNullOrEmpty(onPath))
            {
                return onPath;
            }

            string localPyDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Programs",
                "Python");
            string foundLocal = FindVersionedPython(localPyDir, "pythonw.exe");
            if (!string.IsNullOrEmpty(foundLocal))
            {
                return foundLocal;
            }

            string systemDrive = Environment.GetEnvironmentVariable("SystemDrive") ?? "C:";
            string foundRoot = FindVersionedPython(systemDrive + Path.DirectorySeparatorChar, "pythonw.exe");
            if (!string.IsNullOrEmpty(foundRoot))
            {
                return foundRoot;
            }

            return FindOnPath("python.exe");
        }

        private static string FindVersionedPython(string parentDir, string exeName)
        {
            try
            {
                if (!Directory.Exists(parentDir))
                {
                    return null;
                }
                foreach (string dir in Directory.GetDirectories(parentDir, "Python*")
                    .OrderByDescending(d => d, StringComparer.OrdinalIgnoreCase))
                {
                    string candidate = Path.Combine(dir, exeName);
                    if (File.Exists(candidate))
                    {
                        return candidate;
                    }
                }
            }
            catch
            {
                // Ignore inaccessible roots.
            }
            return null;
        }

        private static string FindOnPath(string exeName)
        {
            string pathEnv = Environment.GetEnvironmentVariable("PATH") ?? string.Empty;
            foreach (string entry in pathEnv.Split(Path.PathSeparator))
            {
                string trimmed = entry.Trim().Trim('"');
                if (string.IsNullOrEmpty(trimmed))
                {
                    continue;
                }
                try
                {
                    string candidate = Path.Combine(trimmed, exeName);
                    if (File.Exists(candidate))
                    {
                        return candidate;
                    }
                }
                catch
                {
                    // Ignore malformed PATH entries.
                }
            }
            return null;
        }
    }
}
