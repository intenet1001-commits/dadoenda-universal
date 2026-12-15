using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Dadoenda.Windows;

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
            Console.WriteLine("PASS Windows shortcuts, USB selection, Android actions, iPhone app list/launch and both PNG paths.");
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

    private static int PhoneFixture(string[] args)
    {
        var command = string.Join(" ", args);
        switch (command)
        {
            case "devices -l":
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
