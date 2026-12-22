using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Dadoenda.Windows;
using Shortcut = Dadoenda.Windows.Shortcut;

internal static class WindowsVerification
{
    private static readonly byte[] Png = Convert.FromBase64String(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aDXsAAAAASUVORK5CYII=");

    private static void Require(bool value, string description)
    {
        if (!value) throw new InvalidOperationException(description);
    }

    private static void Invalid(Action work, string description)
    {
        try { work(); }
        catch (ArgumentException) { return; }
        throw new InvalidOperationException(description);
    }

    [STAThread]
    public static int Main(string[] args)
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        if (Path.GetFileName(Environment.GetCommandLineArgs()[0]).Equals("phone-fixture.exe",
            StringComparison.OrdinalIgnoreCase)) return PhoneFixture(args);

        var directory = Path.Combine(Path.GetTempPath(), "DadoendaWindowsTest-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(directory);
        try
        {
            CheckShortcuts(directory);
            CheckDevices(directory);
            CheckDashboard();
            Console.WriteLine("PASS Windows shortcuts, USB selection, Android actions, iPhone app list/launch, both PNG paths and dashboard state.");
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error);
            return 1;
        }
        finally
        {
            foreach (var path in Directory.GetFiles(directory)) File.Delete(path);
            Directory.Delete(directory);
        }
    }

    private static void CheckShortcuts(string directory)
    {
        var store = new ShortcutStore(Path.Combine(directory, "shortcuts.json"));
        Require(store.Load().Count == 0, "New store is empty.");
        var site = new Shortcut { Kind = "웹사이트", Name = "한국어", Address = "example.com" };
        Require(site.Destination() == "https://example.com/", "Website scheme normalization.");
        var file = Path.Combine(directory, "파일 이름.txt");
        File.WriteAllText(file, "data");
        Require(new Shortcut { Kind = "파일·폴더", Address = file }.Destination() == file, "Absolute Unicode path.");
        Invalid(() => new Shortcut { Kind = "웹사이트", Address = "file:///C:/Windows" }.Destination(), "Non-web scheme.");
        Invalid(() => new Shortcut { Kind = "웹사이트", Address = "https://user@example.com" }.Destination(), "Embedded credentials.");
        Invalid(() => new Shortcut { Kind = "파일·폴더", Address = "C:relative.txt" }.Destination(), "Drive-relative path.");
        Invalid(() => new Shortcut { Kind = "Windows 앱", Address = file }.Destination(), "Non-app extension.");
        store.Save(new List<Shortcut> { site });
        Require(store.Load().Single().Name == "한국어", "Unicode persistence.");
        site.Name = "편집";
        store.Save(new List<Shortcut> { site });
        Require(store.Load().Single().Name == "편집", "Atomic replacement.");
    }

    private static void CheckDevices(string directory)
    {
        var fixture = Path.Combine(directory, "phone-fixture.exe");
        File.Copy(Environment.GetCommandLineArgs()[0], fixture);
        Environment.SetEnvironmentVariable("PHONE_ADB", fixture);
        Environment.SetEnvironmentVariable("PHONE_PMD", fixture);
        var android = Devices.Android();
        Require(android.Count == 2 && android[0].Ready && !android[1].Ready, "Android readiness/deduplication.");
        foreach (var action in new[] { "home", "back", "settings" })
            Devices.AndroidAction(android[0], action, null);
        var rejected = false;
        try { Devices.AndroidAction(android[1], "home", null); }
        catch (InvalidOperationException) { rejected = true; }
        Require(rejected, "Unauthorized Android is refused.");

        var androidPng = Path.Combine(directory, "Android 캡처.png");
        Devices.AndroidAction(android[0], "screen", androidPng);
        Require(File.ReadAllBytes(androidPng).SequenceEqual(Png), "Android screenshot bytes.");

        var iphone = Devices.IPhones().Single();
        Require(iphone.Ready && iphone.Name == "내 아이폰", "Filter iPad and decode UTF-8.");
        var apps = Devices.IPhoneApps(iphone);
        Require(apps.Count == 1 && apps[0].Name == "카메라", "Filter invalid bundle identifiers.");
        Devices.IPhoneLaunch(iphone, apps[0]);
        var iphonePng = Path.Combine(directory, "iPhone 캡처.png");
        Devices.IPhoneScreen(iphone, iphonePng);
        Require(File.ReadAllBytes(iphonePng).SequenceEqual(Png), "iPhone screenshot bytes.");

        Environment.SetEnvironmentVariable("FIXTURE_IPHONE_USB", "missing-service");
        try
        {
            var serviceHelp = false;
            try { Devices.IPhones(); }
            catch (InvalidOperationException error) { serviceHelp = error.Message.Contains("Apple Devices"); }
            Require(serviceHelp, "An unavailable Apple USB service should show setup guidance.");

            Environment.SetEnvironmentVariable("FIXTURE_IPHONE_USB", "empty");
            Require(Devices.IPhones().Count == 0, "An available service with no iPhone returns no devices.");
        }
        finally { Environment.SetEnvironmentVariable("FIXTURE_IPHONE_USB", null); }
    }

    // Runs after CheckDevices, which points PHONE_ADB and PHONE_PMD at the fixture. Never saves shortcuts.
    private static void CheckDashboard()
    {
        using (var form = new Dashboard { StartPosition = FormStartPosition.Manual, Location = new Point(-5000, -5000), ShowInTaskbar = false })
        {
            form.Show();
            var tabs = Controls(form).OfType<TabControl>().Single();
            var status = Controls(form).OfType<Label>().Single(label => label.AccessibleName == "작업 상태");
            Call(form, "Report", new string('가', 300));
            Require(status.Right <= form.ClientSize.Width && tabs.Right <= form.ClientSize.Width,
                "A long message wraps inside the window before any resize.");

            var list = Controls(form).OfType<ListView>().Single();
            Field(form, "shortcuts", new List<Shortcut> { new Shortcut { Name = "a", Kind = "웹사이트", Address = "example.com" } });
            Field(form, "shortcutsReadable", true);
            Call(form, "ShowShortcuts");
            list.Items[0].Selected = true;
            RequireButtons(tabs.TabPages[0], true, "열기", "편집", "삭제");
            Field(form, "shortcuts", new List<Shortcut>());
            Call(form, "ShowShortcuts");
            RequireButtons(tabs.TabPages[0], false, "열기", "편집", "삭제");

            tabs.SelectedIndex = 1;
            WaitIdle(tabs.TabPages[1]);
            RequireButtons(tabs.TabPages[1], true, "홈으로", "화면 캡처");
            Environment.SetEnvironmentVariable("FIXTURE_ANDROID", "empty");
            try { Finish((Task)Call(form, "RefreshAndroid")); }
            finally { Environment.SetEnvironmentVariable("FIXTURE_ANDROID", null); }
            RequireButtons(tabs.TabPages[1], false, "홈으로", "뒤로", "기기 설정", "화면 캡처");

            tabs.SelectedIndex = 2;
            WaitIdle(tabs.TabPages[2]);
            Finish((Task)Call(form, "ReadIPhoneApps"));
            var apps = Controls(tabs.TabPages[2]).OfType<ListBox>().Single();
            apps.SelectedIndex = 0;
            RequireButtons(tabs.TabPages[2], true, "앱 목록", "선택한 앱 열기", "화면 캡처");
            Controls(tabs.TabPages[2]).OfType<TextBox>().Single().Text = "없는 앱";
            RequireButtons(tabs.TabPages[2], false, "선택한 앱 열기");
            Environment.SetEnvironmentVariable("FIXTURE_IPHONE_USB", "empty");
            try { Finish((Task)Call(form, "RefreshIPhone")); }
            finally { Environment.SetEnvironmentVariable("FIXTURE_IPHONE_USB", null); }
            RequireButtons(tabs.TabPages[2], false, "앱 목록", "선택한 앱 열기", "화면 캡처");
        }
    }

    private static IEnumerable<Control> Controls(Control parent)
    {
        return parent.Controls.Cast<Control>().SelectMany(child => new[] { child }.Concat(Controls(child)));
    }

    private static void RequireButtons(Control parent, bool enabled, params string[] names)
    {
        foreach (var name in names)
            Require(Controls(parent).OfType<Button>().Single(button => button.Text == name).Enabled == enabled,
                "Button '" + name + "' should be " + (enabled ? "enabled." : "disabled when nothing is selected."));
    }

    private static object Call(Dashboard form, string method, params object[] arguments)
    {
        return typeof(Dashboard).GetMethod(method, BindingFlags.Instance | BindingFlags.NonPublic).Invoke(form, arguments);
    }

    private static void Field(Dashboard form, string name, object value)
    {
        typeof(Dashboard).GetField(name, BindingFlags.Instance | BindingFlags.NonPublic).SetValue(form, value);
    }

    private static void WaitIdle(TabPage tab)
    {
        Pump(() => tab.Controls[0].Enabled);
    }

    private static void Finish(Task task)
    {
        Pump(() => task.IsCompleted);
        task.GetAwaiter().GetResult();
    }

    private static void Pump(Func<bool> done)
    {
        var end = DateTime.UtcNow.AddSeconds(20);
        do { Application.DoEvents(); Thread.Sleep(10); } while (!done() && DateTime.UtcNow < end);
        Require(done(), "Dashboard work finished in time.");
    }

    private static int PhoneFixture(string[] args)
    {
        var command = string.Join(" ", args);
        switch (command)
        {
            case "devices -l":
                if (Environment.GetEnvironmentVariable("FIXTURE_ANDROID") == "empty") return 0;
                Console.WriteLine("List of devices attached\r\nserial-1\tdevice model:Pixel_9\r\nlocked\tunauthorized\r\nserial-1\tdevice");
                return 0;
            case "-s serial-1 shell input keyevent KEYCODE_HOME":
            case "-s serial-1 shell input keyevent KEYCODE_BACK":
            case "-s serial-1 shell am start -a android.settings.SETTINGS":
            case "developer dvt launch --udid apple-1 --no-kill-existing com.apple.camera":
                return 0;
            case "-s serial-1 exec-out screencap -p":
                Console.OpenStandardOutput().Write(Png, 0, Png.Length);
                return 0;
            case "usbmux list --usb":
                if (Environment.GetEnvironmentVariable("FIXTURE_IPHONE_USB") == "missing-service")
                {
                    Console.Error.WriteLine("ERROR Failed to connect to usbmuxd socket. Make sure it's running.");
                    return 1;
                }
                if (Environment.GetEnvironmentVariable("FIXTURE_IPHONE_USB") == "empty")
                {
                    Console.WriteLine("[]");
                    return 0;
                }
                Console.WriteLine("[{\"Identifier\":\"apple-1\",\"ProductType\":\"iPhone17,1\",\"DeviceName\":\"내 아이폰\"},{\"Identifier\":\"ipad\",\"ProductType\":\"iPad14,3\"}]");
                return 0;
            case "apps list --udid apple-1":
                Console.WriteLine("{\"com.apple.camera\":{\"CFBundleDisplayName\":\"카메라\",\"Metadata\":\""
                    + new string('x', 2 * 1024 * 1024) + "\"},\"bad id\":{}}");
                return 0;
        }
        if (args.Length == 6 && string.Join(" ", args.Take(5)) == "developer dvt screenshot --udid apple-1")
        {
            File.WriteAllBytes(args[5], Png);
            return 0;
        }
        Console.Error.WriteLine("Unexpected device command: " + command);
        return 2;
    }
}
