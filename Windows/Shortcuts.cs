using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

namespace Dadoenda.Windows
{
    internal sealed class Shortcut
    {
        public string Name { get; set; }
        public string Kind { get; set; }
        public string Address { get; set; }

        public string Destination()
        {
            var address = (Address ?? "").Trim();
            if (Kind == "웹사이트")
            {
                Uri uri;
                var source = address.Contains("://") ? address : "https://" + address;
                if (address.IndexOfAny(new[] { ' ', '\r', '\n', '\t', '\\' }) >= 0
                    || !Uri.TryCreate(source, UriKind.Absolute, out uri)
                    || (uri.Scheme != "https" && uri.Scheme != "http")
                    || uri.Host.Length == 0 || uri.UserInfo.Length != 0)
                    throw new ArgumentException("올바른 웹 주소를 입력하세요.");
                return uri.AbsoluteUri;
            }

            if (Kind != "Windows 앱" && Kind != "파일·폴더")
                throw new ArgumentException("바로가기 유형을 선택하세요.");
            bool driveAbsolute = address.Length > 2 && char.IsLetter(address[0]) && address[1] == ':'
                && (address[2] == '\\' || address[2] == '/');
            bool unc = address.StartsWith(@"\\") && !address.StartsWith(@"\\?\") && !address.StartsWith(@"\\.\");
            if ((!driveAbsolute && !unc) || (!File.Exists(address) && !Directory.Exists(address)))
                throw new ArgumentException("현재 열 수 있는 앱, 파일 또는 폴더를 선택하세요.");
            if (Kind == "Windows 앱" && (!File.Exists(address)
                || !new HashSet<string>(StringComparer.OrdinalIgnoreCase) { ".exe", ".lnk", ".appref-ms" }.Contains(Path.GetExtension(address))))
                throw new ArgumentException("Windows 앱 실행 파일 또는 바로가기 파일을 선택하세요.");
            return Path.GetFullPath(address);
        }

        public void Open()
        {
            Process.Start(new ProcessStartInfo(Destination()) { UseShellExecute = true });
        }
    }

    internal sealed class ShortcutStore
    {
        private const int ReplaceExisting = 0x1;
        private const int WriteThrough = 0x8;

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool MoveFileEx(string source, string destination, int flags);

        private readonly string path;
        private readonly JavaScriptSerializer json = new JavaScriptSerializer();

        public ShortcutStore(string path)
        {
            this.path = path;
        }

        public List<Shortcut> Load()
        {
            if (!File.Exists(path)) return new List<Shortcut>();
            var entries = json.Deserialize<List<Shortcut>>(File.ReadAllText(path, Encoding.UTF8));
            if (entries == null || entries.Exists(item => item == null))
                throw new InvalidDataException("바로가기 파일을 읽을 수 없습니다.");
            return entries;
        }

        public void Save(List<Shortcut> entries)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            var temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try
            {
                File.WriteAllText(temporary, json.Serialize(entries), Encoding.UTF8);
                if (!MoveFileEx(temporary, path, ReplaceExisting | WriteThrough))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
            }
            finally
            {
                File.Delete(temporary);
            }
        }
    }
}
