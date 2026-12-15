using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace Dadoenda.Windows
{
    internal sealed class Device
    {
        public string Id;
        public string Name;
        public string State;
        public bool Ready { get { return State == "device"; } }

        public override string ToString()
        {
            if (Ready) return Name;
            if (State == "unauthorized") return Name + " (USB 디버깅 허용 필요)";
            if (State == "offline") return Name + " (오프라인)";
            return Name + " (" + State + ")";
        }
    }

    internal sealed class PhoneApp
    {
        public string Id;
        public string Name;
        public override string ToString() { return Name; }
    }

    internal static class Devices
    {
        private static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        private static readonly byte[] Png = { 137, 80, 78, 71, 13, 10, 26, 10 };

        public static string AdbPath()
        {
            return FindExecutable("adb.exe", Environment.GetEnvironmentVariable("PHONE_ADB"),
                Combine(Environment.GetEnvironmentVariable("ANDROID_HOME"), "platform-tools", "adb.exe"),
                Combine(Environment.GetEnvironmentVariable("ANDROID_SDK_ROOT"), "platform-tools", "adb.exe"),
                Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "Android", "Sdk", "platform-tools", "adb.exe"));
        }

        public static string IPhoneToolPath()
        {
            var local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            var python = Combine(local, "Programs", "Python");
            var candidates = new List<string> { Environment.GetEnvironmentVariable("PHONE_PMD") };
            if (!string.IsNullOrEmpty(python) && Directory.Exists(python))
                candidates.AddRange(Directory.GetDirectories(python, "Python*").OrderByDescending(path => path)
                    .Select(path => Path.Combine(path, "Scripts", "pymobiledevice3.exe")));
            var roamingPython = Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Python");
            if (!string.IsNullOrEmpty(roamingPython) && Directory.Exists(roamingPython))
                candidates.AddRange(Directory.GetDirectories(roamingPython, "Python*").OrderByDescending(path => path)
                    .Select(path => Path.Combine(path, "Scripts", "pymobiledevice3.exe")));
            return FindExecutable("pymobiledevice3.exe", candidates.ToArray());
        }

        private static string Combine(string root, params string[] parts)
        {
            return string.IsNullOrWhiteSpace(root) ? null : Path.Combine(new[] { root }.Concat(parts).ToArray());
        }

        private static string FindExecutable(string name, params string[] candidates)
        {
            var path = Environment.GetEnvironmentVariable("PATH") ?? "";
            var onPath = path.Split(Path.PathSeparator).Select(folder => Combine(folder.Trim().Trim('"'), name));
            return candidates.Concat(onPath).FirstOrDefault(candidate =>
                !string.IsNullOrEmpty(candidate) && Path.IsPathRooted(candidate)
                && Path.GetExtension(candidate).Equals(".exe", StringComparison.OrdinalIgnoreCase)
                && File.Exists(candidate));
        }

        private static string Need(string path, string message)
        {
            if (path == null) throw new InvalidOperationException(message);
            return path;
        }

        private static string Adb()
        {
            return Need(AdbPath(), "Android SDK Platform-Tools에서 adb.exe를 설치한 후 연결 준비를 확인하세요.");
        }

        private static string IPhoneTool()
        {
            return Need(IPhoneToolPath(), "연결 준비의 안내에 따라 pymobiledevice3를 설치하세요.");
        }

        public static List<Device> Android()
        {
            return ParseAndroid(ReadText(Run(Adb(), 15, "devices", "-l")));
        }

        internal static List<Device> ParseAndroid(string output)
        {
            var devices = new List<Device>();
            var seen = new HashSet<string>(StringComparer.Ordinal);
            foreach (var line in output.Split('\n'))
            {
                var row = line.Trim();
                if (row.Length == 0 || row.StartsWith("List of devices") || row.StartsWith("*")) continue;
                var columns = row.Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
                if (columns.Length < 2 || columns[0].StartsWith("-") || !seen.Add(columns[0])) continue;
                var model = columns.Skip(2).FirstOrDefault(value => value.StartsWith("model:"));
                devices.Add(new Device {
                    Id = columns[0], State = columns[1],
                    Name = (model == null ? "Android" : model.Substring(6).Replace('_', ' ')) + " · " + columns[0]
                });
            }
            return devices;
        }

        public static void AndroidAction(Device device, string action, string destination)
        {
            var adb = Adb();
            EnsureReady(device, ParseAndroid(ReadText(Run(adb, 15, "devices", "-l"))));
            string[] command;
            switch (action)
            {
                case "home": command = new[] { "shell", "input", "keyevent", "KEYCODE_HOME" }; break;
                case "back": command = new[] { "shell", "input", "keyevent", "KEYCODE_BACK" }; break;
                case "settings": command = new[] { "shell", "am", "start", "-a", "android.settings.SETTINGS" }; break;
                case "screen": command = new[] { "exec-out", "screencap", "-p" }; break;
                default: throw new ArgumentException("지원하지 않는 Android 작업입니다.");
            }
            var result = Run(adb, 25, new[] { "-s", device.Id }.Concat(command).ToArray());
            if (action == "screen") SavePng(result, destination);
            if (action == "settings" && Regex.IsMatch(ReadText(result), @"(?m)^(Error|Exception)"))
                throw new InvalidOperationException(ReadText(result).Trim());
        }

        public static List<Device> IPhones()
        {
            try
            {
                return ParseIPhones(ReadText(Run(IPhoneTool(), 25, "usbmux", "list", "--usb")));
            }
            catch (InvalidOperationException error)
            {
                if (error.Message.IndexOf("Failed to connect to usbmuxd socket", StringComparison.OrdinalIgnoreCase) < 0)
                    throw;
                throw new InvalidOperationException(
                    "Apple USB 서비스에 연결할 수 없습니다. 연결 준비에서 Apple Devices를 설치하거나, Windows 서비스에서 Apple Mobile Device Service가 설치되어 실행 중인지 확인하세요.", error);
            }
        }

        internal static List<Device> ParseIPhones(string output)
        {
            var rows = Json.Deserialize<List<Dictionary<string, object>>>(output);
            return rows.Select(row => {
                var id = Field(row, "Identifier");
                var model = Field(row, "ProductType");
                var name = Field(row, "DeviceName");
                if (id.Length == 0 || id.StartsWith("-") || !model.StartsWith("iPhone")) return null;
                return new Device { Id = id, Name = name.Length == 0 ? model : name, State = "device" };
            }).Where(device => device != null).GroupBy(device => device.Id).Select(group => group.First()).ToList();
        }

        public static List<PhoneApp> IPhoneApps(Device device)
        {
            var tool = IPhoneTool();
            EnsureReady(device, IPhones());
            return ParseIPhoneApps(ReadText(Run(tool, 30, "apps", "list", "--udid", device.Id)));
        }

        internal static List<PhoneApp> ParseIPhoneApps(string output)
        {
            var rows = Json.Deserialize<Dictionary<string, Dictionary<string, object>>>(output);
            return rows.Where(row => ValidBundle(row.Key)).Select(row => {
                var name = Field(row.Value, "CFBundleDisplayName");
                if (name.Length == 0) name = Field(row.Value, "CFBundleName");
                return new PhoneApp { Id = row.Key, Name = name.Length == 0 ? row.Key : name };
            }).OrderBy(app => app.Name, StringComparer.CurrentCultureIgnoreCase).ToList();
        }

        public static void IPhoneLaunch(Device device, PhoneApp app)
        {
            if (!ValidBundle(app.Id)) throw new ArgumentException("실행할 앱을 목록에서 선택하세요.");
            var tool = IPhoneTool();
            EnsureReady(device, IPhones());
            Run(tool, 60, "developer", "dvt", "launch", "--udid", device.Id, "--no-kill-existing", app.Id);
        }

        public static void IPhoneScreen(Device device, string destination)
        {
            var tool = IPhoneTool();
            EnsureReady(device, IPhones());
            var temporary = Path.Combine(Path.GetTempPath(), Guid.NewGuid().ToString("N") + ".png");
            try
            {
                Run(tool, 60, "developer", "dvt", "screenshot", "--udid", device.Id, temporary);
                SavePng(File.ReadAllBytes(temporary), destination);
            }
            finally
            {
                File.Delete(temporary);
            }
        }

        private static void EnsureReady(Device selected, List<Device> devices)
        {
            if (!devices.Any(device => device.Id == selected.Id && device.Ready))
                throw new InvalidOperationException("선택한 기기의 연결과 잠금 해제를 확인하고 다시 검색하세요.");
        }

        private static bool ValidBundle(string id)
        {
            return Regex.IsMatch(id, @"\A[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z0-9-]+\z");
        }

        private static string Field(Dictionary<string, object> row, string name)
        {
            object value;
            return row.TryGetValue(name, out value) ? value as string ?? "" : "";
        }

        private static void SavePng(byte[] bytes, string destination)
        {
            if (bytes.Length <= Png.Length || !bytes.Take(Png.Length).SequenceEqual(Png))
                throw new InvalidDataException("기기에서 올바른 PNG 화면을 받지 못했습니다.");
            File.WriteAllBytes(destination, bytes);
        }

        internal static string Quote(string argument)
        {
            return "\"" + Regex.Replace(argument, "(\\\\*)(\"|$)", "$1$1$2")
                .Replace("\"", "\\\"") + "\"";
        }

        private static string ReadText(byte[] bytes)
        {
            return Encoding.UTF8.GetString(bytes).TrimStart('\uFEFF');
        }

        private static byte[] Run(string executable, int seconds, params string[] arguments)
        {
            var start = new ProcessStartInfo(executable, string.Join(" ", arguments.Select(Quote))) {
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, RedirectStandardError = true,
                StandardErrorEncoding = Encoding.UTF8, WorkingDirectory = Path.GetDirectoryName(executable)
            };
            start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            start.EnvironmentVariables["NO_COLOR"] = "1";
            using (var process = Process.Start(start))
            using (var output = new MemoryStream())
            {
                Task copy = process.StandardOutput.BaseStream.CopyToAsync(output);
                var error = process.StandardError.ReadToEndAsync();
                if (!process.WaitForExit(seconds * 1000) || !Task.WaitAll(new Task[] { copy, error }, 3000))
                {
                    if (!process.HasExited) process.Kill();
                    throw new TimeoutException(Path.GetFileName(executable) + " 응답 시간이 초과되었습니다.");
                }
                byte[] result = output.ToArray();
                if (process.ExitCode != 0)
                {
                    var message = string.IsNullOrWhiteSpace(error.Result) ? ReadText(result) : error.Result;
                    message = message.Trim();
                    throw new InvalidOperationException(message.Length == 0
                        ? Path.GetFileName(executable) + " 오류 (" + process.ExitCode + ")"
                        : message.Substring(0, Math.Min(message.Length, 1500)));
                }
                return result;
            }
        }
    }
}
