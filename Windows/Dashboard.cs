using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace Dadoenda.Windows
{
    internal static class Program
    {
        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new Dashboard());
        }
    }

    internal sealed class Dashboard : Form
    {
        private readonly Label status = new Label();
        private readonly ListView shortcutList = new ListView();
        private readonly ComboBox androidDevices = DeviceSelector("Android 기기");
        private readonly ComboBox iphoneDevices = DeviceSelector("iPhone 기기");
        private readonly ListBox iphoneApps = new ListBox();
        private readonly TextBox appFilter = new TextBox();
        private readonly Panel android = new Panel();
        private readonly Panel iphone = new Panel();
        private readonly ShortcutStore store = new ShortcutStore(Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "DadoendaUniversal", "shortcuts.json"));
        private List<Shortcut> shortcuts = new List<Shortcut>();
        private List<PhoneApp> apps = new List<PhoneApp>();
        private bool shortcutsReadable = true;
        // Clearing a list drops its selection without raising SelectedIndexChanged, so callers run these after a clear.
        private Action shortcutSelectionChanged, androidSelectionChanged, iphoneSelectionChanged, appSelectionChanged;

        public Dashboard()
        {
            Text = "다된다 유니버셜";
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(820, 535);
            MinimumSize = new Size(650, 490);
            AutoScaleMode = AutoScaleMode.Font;
            Font = new Font("Segoe UI", 10);
            Icon = SystemIcons.Application;

            var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 3, Padding = new Padding(20, 12, 20, 10) };
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            var title = new Label { Text = "다된다 유니버셜", AutoSize = true, Font = new Font(Font.FontFamily, 23, FontStyle.Bold), Margin = new Padding(0, 4, 0, 14) };
            var tabs = new TabControl { Dock = DockStyle.Fill };
            var shortcutTab = Tab(tabs, "바로가기");
            var androidTab = Tab(tabs, "Android");
            var iphoneTab = Tab(tabs, "iPhone");
            var setupTab = Tab(tabs, "연결 준비");
            status.AutoSize = true;
            status.Margin = new Padding(0, 10, 0, 2);
            status.AccessibleName = "작업 상태";
            Action wrapStatus = delegate { status.MaximumSize = new Size(Math.Max(400, ClientSize.Width - 45), 0); };
            Resize += delegate { wrapStatus(); };
            wrapStatus();
            layout.Controls.Add(title, 0, 0);
            layout.Controls.Add(tabs, 0, 1);
            layout.Controls.Add(status, 0, 2);
            Controls.Add(layout);

            BuildShortcuts(shortcutTab);
            BuildAndroid(androidTab);
            BuildIPhone(iphoneTab);
            BuildSetup(setupTab);
            try { shortcuts = store.Load(); }
            catch (Exception error) { shortcutsReadable = false; Report("바로가기를 읽지 못했습니다. " + error.Message); }
            ShowShortcuts();
            tabs.SelectedIndexChanged += async delegate {
                Report("");
                if (tabs.SelectedTab == androidTab && android.Enabled && androidDevices.Items.Count == 0)
                    await RefreshAndroid();
                if (tabs.SelectedTab == iphoneTab && iphone.Enabled && iphoneDevices.Items.Count == 0)
                    await RefreshIPhone();
            };
        }

        private static TabPage Tab(TabControl tabs, string title)
        {
            var page = new TabPage(title) { UseVisualStyleBackColor = true, Padding = new Padding(14) };
            tabs.TabPages.Add(page);
            return page;
        }

        private static Button Button(string text, EventHandler handler)
        {
            var button = new Button { Text = text, AutoSize = true, Padding = new Padding(6, 3, 6, 3), Margin = new Padding(0, 0, 6, 4) };
            button.Click += handler;
            return button;
        }

        private static ComboBox DeviceSelector(string name)
        {
            return new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = 305, AccessibleName = name };
        }

        private static FlowLayoutPanel Toolbar(params Control[] controls)
        {
            var toolbar = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink };
            toolbar.Controls.AddRange(controls);
            return toolbar;
        }

        private static TableLayoutPanel Stack(Control container, params Control[] controls)
        {
            var stack = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = controls.Length };
            for (var index = 0; index < controls.Length; index++)
            {
                var style = index == controls.Length - 1 ? new RowStyle(SizeType.Percent, 100) : new RowStyle(SizeType.AutoSize);
                stack.RowStyles.Add(style);
                stack.Controls.Add(controls[index], 0, index);
            }
            container.Controls.Add(stack);
            return stack;
        }

        private static Label Note(string text)
        {
            return new Label { Text = text, AutoSize = true, MaximumSize = new Size(600, 0), Margin = new Padding(0, 6, 0, 10) };
        }

        private void Report(string message)
        {
            var line = string.Join(" ", message.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries));
            status.Text = line.Length <= 420 ? line : line.Substring(0, 417) + "...";
        }

        private void BuildShortcuts(TabPage tab)
        {
            shortcutList.Dock = DockStyle.Fill;
            shortcutList.View = View.Details;
            shortcutList.FullRowSelect = true;
            shortcutList.MultiSelect = false;
            shortcutList.AccessibleName = "바로가기 목록";
            shortcutList.Columns.Add("이름", 185);
            shortcutList.Columns.Add("유형", 110);
            shortcutList.Columns.Add("대상", 430);
            shortcutList.DoubleClick += delegate { OpenShortcut(); };
            shortcutList.KeyDown += delegate(object sender, KeyEventArgs key) {
                if (key.KeyCode == Keys.Enter) { OpenShortcut(); key.SuppressKeyPress = true; }
            };
            var add = Button("추가", delegate { EditShortcut(-1); });
            var open = Button("열기", delegate { OpenShortcut(); });
            var edit = Button("편집", delegate { if (SelectedShortcut >= 0) EditShortcut(SelectedShortcut); });
            var delete = Button("삭제", delegate { DeleteShortcut(); });
            add.Enabled = shortcutsReadable;
            shortcutSelectionChanged = delegate {
                open.Enabled = SelectedShortcut >= 0;
                edit.Enabled = delete.Enabled = shortcutsReadable && open.Enabled;
            };
            shortcutList.SelectedIndexChanged += delegate { shortcutSelectionChanged(); };
            Shown += delegate { add.Enabled = shortcutsReadable; };
            open.Enabled = edit.Enabled = delete.Enabled = false;
            Stack(tab, Toolbar(add, open, edit, delete), shortcutList);
        }

        private int SelectedShortcut
        {
            get { return shortcutList.SelectedIndices.Count == 0 ? -1 : shortcutList.SelectedIndices[0]; }
        }

        private void ShowShortcuts()
        {
            shortcutList.BeginUpdate();
            shortcutList.Items.Clear();
            foreach (var shortcut in shortcuts)
                shortcutList.Items.Add(new ListViewItem(new[] { shortcut.Name, shortcut.Kind, shortcut.Address }));
            shortcutList.EndUpdate();
            shortcutSelectionChanged();
        }

        private void OpenShortcut()
        {
            if (SelectedShortcut < 0) return;
            try { shortcuts[SelectedShortcut].Open(); Report(""); }
            catch (Exception error) { Report(error.Message); }
        }

        private void EditShortcut(int index)
        {
            if (!shortcutsReadable) return;
            using (var editor = new ShortcutEditor(index < 0 ? null : shortcuts[index]))
            {
                if (editor.ShowDialog(this) != DialogResult.OK) return;
                var next = new List<Shortcut>(shortcuts);
                if (index < 0) next.Add(editor.Result);
                else next[index] = editor.Result;
                SaveShortcuts(next);
            }
        }

        private void DeleteShortcut()
        {
            var index = SelectedShortcut;
            if (index < 0 || !shortcutsReadable) return;
            if (MessageBox.Show(this, "‘" + shortcuts[index].Name + "’ 바로가기를 삭제할까요?", Text,
                MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
            var next = new List<Shortcut>(shortcuts);
            next.RemoveAt(index);
            SaveShortcuts(next);
        }

        private void SaveShortcuts(List<Shortcut> next)
        {
            try { store.Save(next); shortcuts = next; ShowShortcuts(); Report("바로가기를 저장했습니다."); }
            catch (Exception error) { Report(error.Message); }
        }

        private void BuildAndroid(TabPage tab)
        {
            tab.Controls.Add(android);
            android.Dock = DockStyle.Fill;
            var home = Button("홈으로", async delegate { await AndroidAction("home"); });
            var back = Button("뒤로", async delegate { await AndroidAction("back"); });
            var settings = Button("기기 설정", async delegate { await AndroidAction("settings"); });
            var screen = Button("화면 캡처", async delegate { await AndroidAction("screen"); });
            var buttons = Toolbar(home, back, settings, screen);
            buttons.Enabled = false;
            androidSelectionChanged = delegate {
                var device = androidDevices.SelectedItem as Device;
                buttons.Enabled = device != null && device.Ready;
            };
            androidDevices.SelectedIndexChanged += delegate { androidSelectionChanged(); };
            Stack(android,
                Toolbar(androidDevices, Button("새로고침", async delegate { await RefreshAndroid(); })),
                Note("데이터 케이블로 연결한 뒤 기기에서 USB 디버깅을 허용하세요."),
                buttons,
                new Panel());
        }

        private async Task RefreshAndroid()
        {
            await Work(android, "Android 기기 검색 중...", async delegate {
                var prior = androidDevices.SelectedItem as Device;
                androidDevices.Items.Clear();
                androidSelectionChanged();
                var devices = await Task.Run(() => Devices.Android());
                SetDevices(androidDevices, devices, prior);
                Report(devices.Count == 0 ? "연결된 Android 기기가 없습니다." : "Android 기기 " + devices.Count + "대");
            });
        }

        private async Task AndroidAction(string action)
        {
            var phone = androidDevices.SelectedItem as Device;
            if (phone == null || !phone.Ready) return;
            var path = action == "screen" ? CapturePath("Android") : null;
            if (action == "screen" && path == null) return;
            await Work(android, "Android 요청 처리 중...", async delegate {
                await Task.Run(() => Devices.AndroidAction(phone, action, path));
                Report(path == null ? "Android 요청을 완료했습니다." : "PNG 저장 완료 " + path);
            });
        }

        private void BuildIPhone(TabPage tab)
        {
            tab.Controls.Add(iphone);
            iphone.Dock = DockStyle.Fill;
            var getApps = Button("앱 목록", async delegate { await ReadIPhoneApps(); });
            var open = Button("선택한 앱 열기", async delegate {
                var device = iphoneDevices.SelectedItem as Device;
                var app = iphoneApps.SelectedItem as PhoneApp;
                if (device == null || app == null) return;
                await Work(iphone, "iPhone 앱을 여는 중...", async delegate {
                    await Task.Run(() => Devices.IPhoneLaunch(device, app));
                    Report(app.Name + " 열기 요청을 완료했습니다.");
                });
            });
            var screenshot = Button("화면 캡처", async delegate {
                var device = iphoneDevices.SelectedItem as Device;
                if (device == null) return;
                var path = CapturePath("iPhone");
                if (path == null) return;
                await Work(iphone, "iPhone 화면을 받는 중...", async delegate {
                    await Task.Run(() => Devices.IPhoneScreen(device, path));
                    Report("PNG 저장 완료 " + path);
                });
            });
            getApps.Enabled = screenshot.Enabled = open.Enabled = false;
            iphoneSelectionChanged = delegate {
                apps.Clear();
                ShowApps();
                getApps.Enabled = screenshot.Enabled = iphoneDevices.SelectedItem is Device;
            };
            iphoneDevices.SelectedIndexChanged += delegate { iphoneSelectionChanged(); };
            appSelectionChanged = delegate { open.Enabled = iphoneApps.SelectedItem is PhoneApp; };
            iphoneApps.SelectedIndexChanged += delegate { appSelectionChanged(); };
            iphoneApps.AccessibleName = "설치 앱 목록";
            iphoneApps.Dock = DockStyle.Fill;
            appFilter.AccessibleName = "앱 검색";
            appFilter.Width = 255;
            appFilter.TextChanged += delegate { ShowApps(); };
            var searchLabel = new Label { Text = "앱 검색", AutoSize = true, Margin = new Padding(0, 6, 7, 0) };
            Stack(iphone,
                Toolbar(iphoneDevices, Button("새로고침", async delegate { await RefreshIPhone(); })),
                Note("USB로 연결하고 iPhone에서 이 컴퓨터를 신뢰하세요. 앱 열기와 캡처에는 개발자 모드가 필요할 수 있습니다."),
                Toolbar(getApps, open, screenshot),
                Toolbar(searchLabel, appFilter),
                iphoneApps);
        }

        private async Task RefreshIPhone()
        {
            await Work(iphone, "iPhone 검색 중...", async delegate {
                var prior = iphoneDevices.SelectedItem as Device;
                iphoneDevices.Items.Clear();
                iphoneSelectionChanged();
                var devices = await Task.Run(() => Devices.IPhones());
                SetDevices(iphoneDevices, devices, prior);
                Report(devices.Count == 0 ? "USB로 연결하고 신뢰한 iPhone이 없습니다." : "iPhone " + devices.Count + "대");
            });
        }

        private async Task ReadIPhoneApps()
        {
            var device = iphoneDevices.SelectedItem as Device;
            if (device == null) return;
            await Work(iphone, "iPhone 앱 목록을 받는 중입니다. iPhone에 신뢰 요청이 뜨면 잠금을 풀고 ‘신뢰’를 누르세요.", async delegate {
                apps.Clear();
                ShowApps();
                try { apps = await Task.Run(() => Devices.IPhoneApps(device)); }
                catch (TimeoutException)
                {
                    Report("iPhone 앱 목록 응답이 지연됐습니다. iPhone의 잠금과 컴퓨터 신뢰를 확인한 뒤 앱 목록을 다시 눌러 주세요.");
                    return;
                }
                ShowApps();
                Report("설치 앱 " + apps.Count + "개");
            });
        }

        private void ShowApps()
        {
            var filter = appFilter.Text.Trim();
            iphoneApps.BeginUpdate();
            iphoneApps.Items.Clear();
            foreach (var app in apps)
                if (app.Name.IndexOf(filter, StringComparison.CurrentCultureIgnoreCase) >= 0
                    || app.Id.IndexOf(filter, StringComparison.OrdinalIgnoreCase) >= 0)
                    iphoneApps.Items.Add(app);
            iphoneApps.EndUpdate();
            appSelectionChanged();
        }

        private static void SetDevices(ComboBox selector, List<Device> devices, Device prior)
        {
            selector.Items.AddRange(devices.Cast<object>().ToArray());
            if (devices.Count == 0) return;
            var index = prior == null ? -1 : devices.FindIndex(device => device.Id == prior.Id);
            selector.SelectedIndex = index >= 0 ? index : 0;
        }

        private async Task Work(Control panel, string message, Func<Task> action)
        {
            if (!panel.Enabled) return;
            panel.Enabled = false;
            Report(message);
            try { await action(); }
            catch (Exception error) { if (!IsDisposed) Report(error.Message); }
            finally { if (!panel.IsDisposed) panel.Enabled = true; }
        }

        private string CapturePath(string device)
        {
            using (var dialog = new SaveFileDialog {
                Filter = "PNG 이미지 (*.png)|*.png", DefaultExt = "png", AddExtension = true,
                FileName = device + "-" + DateTime.Now.ToString("yyyyMMdd-HHmmss") + ".png"
            })
                return dialog.ShowDialog(this) == DialogResult.OK ? dialog.FileName : null;
        }

        private void BuildSetup(TabPage tab)
        {
            var installed = Note("");
            Action check = delegate {
                try {
                    installed.Text = "ADB  " + (Devices.AdbPath() == null ? "설치 필요" : "찾음")
                        + "   ·   pymobiledevice3  " + (Devices.IPhoneToolPath() == null ? "설치 필요" : "찾음");
                } catch (Exception error) { Report(error.Message); }
            };
            var installCommand = "py -m pip install pymobiledevice3==11.74.0";
            Stack(tab,
                installed,
                Toolbar(Button("설치 상태 확인", delegate { check(); })),
                Note("Android  개발자 옵션에서 USB 디버깅을 켜고, 연결할 때 기기의 허용 안내를 확인하세요."),
                Toolbar(LinkButton("Android Platform-Tools", "https://developer.android.com/tools/releases/platform-tools")),
                Note("iPhone  Apple Devices가 제공하는 USB 서비스와 Python이 필요합니다. USB로 연결한 뒤 iPhone의 잠금을 풀고 이 컴퓨터를 신뢰하세요."),
                Toolbar(
                    LinkButton("Apple 연결 안내", "https://support.apple.com/108643"),
                    LinkButton("Python 다운로드", "https://www.python.org/downloads/windows/")),
                Toolbar(Button("iPhone 도구 설치 명령 복사", delegate {
                    try { Clipboard.SetText(installCommand); Report(installCommand); }
                    catch (Exception error) { Report(error.Message); }
                }), Note(installCommand)),
                new Panel());
            check();
        }

        private Button LinkButton(string name, string url)
        {
            return Button(name, delegate {
                try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
                catch (Exception error) { Report(error.Message); }
            });
        }
    }
}
