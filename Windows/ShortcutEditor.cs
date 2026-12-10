using System;
using System.Drawing;
using System.IO;
using System.Windows.Forms;

namespace Dadoenda.Windows
{
    internal sealed class ShortcutEditor : Form
    {
        private readonly TextBox name = new TextBox();
        private readonly TextBox address = new TextBox();
        private readonly ComboBox kind = new ComboBox();
        public Shortcut Result { get; private set; }

        public ShortcutEditor(Shortcut original)
        {
            Text = original == null ? "바로가기 추가" : "바로가기 편집";
            ClientSize = new Size(535, 200);
            StartPosition = FormStartPosition.CenterParent;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            ShowInTaskbar = false;
            Font = new Font("Segoe UI", 10);

            var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 4, Padding = new Padding(16) };
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            for (var index = 0; index < 3; index++) layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Controls.Add(layout);

            AddField(layout, "이름", name, 0);
            AddField(layout, "유형", kind, 1);
            AddField(layout, "대상", address, 2);
            layout.SetColumnSpan(name, 2);
            layout.SetColumnSpan(kind, 2);
            kind.DropDownStyle = ComboBoxStyle.DropDownList;
            kind.Items.AddRange(new object[] { "Windows 앱", "파일·폴더", "웹사이트" });
            var browse = new Button { Text = "파일...", AutoSize = true };
            var folder = new Button { Text = "폴더...", AutoSize = true };
            browse.Click += delegate {
                using (var dialog = new OpenFileDialog {
                    Filter = kind.SelectedIndex == 0
                        ? "Windows 앱 (*.exe;*.lnk;*.appref-ms)|*.exe;*.lnk;*.appref-ms"
                        : "모든 파일 (*.*)|*.*"
                })
                    if (dialog.ShowDialog(this) == DialogResult.OK) SetAddress(dialog.FileName);
            };
            folder.Click += delegate {
                using (var dialog = new FolderBrowserDialog { ShowNewFolderButton = false })
                    if (dialog.ShowDialog(this) == DialogResult.OK) SetAddress(dialog.SelectedPath);
            };
            var pickers = new FlowLayoutPanel { AutoSize = true, WrapContents = false };
            pickers.Controls.AddRange(new Control[] { browse, folder });
            layout.Controls.Add(pickers, 2, 2);
            kind.SelectedIndexChanged += delegate {
                browse.Enabled = kind.SelectedIndex != 2;
                folder.Enabled = kind.SelectedIndex == 1;
            };
            kind.SelectedIndex = original == null ? 2 : Math.Max(0, kind.Items.IndexOf(original.Kind));
            if (original != null) { name.Text = original.Name; address.Text = original.Address; }

            var save = new Button { Text = "저장", AutoSize = true };
            var cancel = new Button { Text = "취소", AutoSize = true, DialogResult = DialogResult.Cancel };
            save.Click += delegate { Save(); };
            var actions = new FlowLayoutPanel { AutoSize = true, Dock = DockStyle.Bottom, FlowDirection = FlowDirection.RightToLeft };
            actions.Controls.AddRange(new Control[] { cancel, save });
            layout.Controls.Add(actions, 0, 3);
            layout.SetColumnSpan(actions, 3);
            AcceptButton = save;
            CancelButton = cancel;
            ActiveControl = name;
        }

        private static void AddField(TableLayoutPanel layout, string label, Control field, int row)
        {
            layout.Controls.Add(new Label { Text = label, AutoSize = true, Margin = new Padding(0, 7, 12, 6) }, 0, row);
            field.AccessibleName = label;
            field.Dock = DockStyle.Fill;
            layout.Controls.Add(field, 1, row);
        }

        private void SetAddress(string path)
        {
            address.Text = path;
            if (name.Text.Trim().Length == 0) name.Text = Path.GetFileName(path.TrimEnd(Path.DirectorySeparatorChar));
        }

        private void Save()
        {
            try
            {
                if (name.Text.Trim().Length == 0) throw new ArgumentException("바로가기 이름을 입력하세요.");
                var shortcut = new Shortcut { Name = name.Text.Trim(), Kind = (string)kind.SelectedItem, Address = address.Text.Trim() };
                shortcut.Destination();
                Result = shortcut;
                DialogResult = DialogResult.OK;
            }
            catch (Exception error)
            {
                MessageBox.Show(this, error.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Information);
            }
        }
    }
}
