using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace AlyxMP
{
    sealed class InstallerForm : Form
    {
        readonly TextBox dirBox = Theme.TextBox();
        readonly Button browseButton = Theme.Button("BROWSE");
        readonly Label dirStatus = Theme.Label("", Theme.UiBold);
        // (this build is for VR: it never installs HLA NoVR, the no-headset mode; uninstall still offers to
        // remove a NoVR that's there)
        readonly CheckBox shortcutCheck = Theme.Check("Create a desktop shortcut", true);
        readonly Button installButton = Theme.Button("INSTALL", true);
        readonly Button uninstallButton = Theme.Button("UNINSTALL");
        readonly ThemeProgress progress = new ThemeProgress();
        readonly Label progressLabel = Theme.Label("Ready", Theme.Ui, Theme.Muted);
        readonly RichTextBox logBox = Theme.LogBox();
        CancellationTokenSource cancel;
        bool busy;
        bool installed;
        readonly bool update;

        public InstallerForm(string presetDir, bool? presetNoVR, bool autoInstall = false, bool shortcut = true, bool update = false,
            bool autoUninstall = false, bool removeNoVR = false)
        {
            this.update = update;
            Text = "Alyx Multiplayer Setup";
            Theme.Apply(this);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }

            // the same look as the launcher: version at the top right, a status line, everything in boxes
            var title = Theme.Label("ALYX MULTIPLAYER", Theme.Title, Theme.Accent);
            title.Location = new Point(18, 10);
            var version = Theme.Label("v" + ModFiles.Label, Theme.Ui, Theme.Muted);
            version.AutoSize = false;
            version.TextAlign = ContentAlignment.TopRight;
            version.SetBounds(470, 14, 150, 18);
            var sub = Theme.Label("Setup - play the Half-Life: Alyx campaign together in VR", Theme.UiBold, Theme.Muted);
            sub.Location = new Point(18, 58);
            Controls.AddRange(new Control[] { title, version, sub });

            var folder = Theme.Section("Half-Life: Alyx folder", new Rectangle(20, 92, 600, 100));
            dirBox.SetBounds(14, 36, 450, 22);
            dirBox.TextChanged += (s, e) => CheckDir();
            browseButton.SetBounds(476, 29, 110, 36);
            browseButton.Click += (s, e) => Browse();
            dirStatus.Location = new Point(14, 72);
            folder.Controls.AddRange(new Control[] { dirBox, browseButton, dirStatus });

            var install = Theme.Section("Install", new Rectangle(20, 202, 600, 130));
            shortcutCheck.Location = new Point(14, 30);
            installButton.SetBounds(14, 60, 450, 56);
            installButton.Click += (s, e) => OnInstallClicked();
            uninstallButton.SetBounds(476, 60, 110, 56);
            uninstallButton.Click += (s, e) => OnUninstallClicked();
            install.Controls.AddRange(new Control[] { shortcutCheck, installButton, uninstallButton });

            var log = Theme.Section("Log", new Rectangle(20, 342, 600, 190));
            progressLabel.Location = new Point(10, 28);
            progress.SetBounds(10, 48, 580, 10);
            logBox.SetBounds(10, 66, 580, 114);
            log.Controls.AddRange(new Control[] { progressLabel, progress, logBox });
            Controls.AddRange(new Control[] { folder, install, log });

            Theme.ScaleLayout(this, new Size(640, 552));

            dirBox.Text = presetDir ?? GamePaths.FindHla() ?? "";
            CheckDir();
            shortcutCheck.Checked = shortcut;
            // after "restart as administrator" setup carries on by itself
            if (autoUninstall) Shown += (s, e) => Uninstall(Dir, removeNoVR);
            else if (autoInstall) Shown += (s, e) => OnInstallClicked();
        }

        string Dir => dirBox.Text.Trim().Trim('"');

        void CheckDir()
        {
            var dir = Dir;
            bool ok = GamePaths.IsValidHla(dir);
            if (ok)
            {
                dirStatus.Text = $"Found Half-Life: Alyx (build {GamePaths.BuildId(dir)})" + (ModFiles.ModInstalled(dir) ? " - AlyxMP is installed" : "");
                dirStatus.ForeColor = Theme.Good;
            }
            else
            {
                dirStatus.Text = dir.Length == 0 ? "Pick the folder Half-Life: Alyx is installed in." : "That folder doesn't contain Half-Life: Alyx (it should contain a \"game\" folder).";
                dirStatus.ForeColor = Theme.Bad;
            }
            uninstallButton.Enabled = ok && !busy && (ModFiles.ModInstalled(dir) || Directory.Exists(ModFiles.LauncherDir(dir)));
            if (installed) return;
            installButton.Enabled = ok && !busy;
            installButton.Text = ok && ModFiles.ModInstalled(dir) ? "UPDATE" : "INSTALL";
        }

        void Browse()
        {
            using (var dlg = new FolderBrowserDialog { Description = "Select your Half-Life Alyx folder (it contains a \"game\" folder)" })
            {
                if (GamePaths.IsValidHla(Dir)) dlg.SelectedPath = Dir;
                if (dlg.ShowDialog(this) == DialogResult.OK) dirBox.Text = dlg.SelectedPath;
            }
        }

        bool EnsureWritable(string dir, string restartArgs)
        {
            if (InstallerCore.CanWrite(GamePaths.Hlvr(dir))) return true;
            if (ConfirmForm.Ask(this, "Restart as administrator?", "Setup needs administrator rights to write to this folder.",
                    "YES, RESTART"))
            {
                try
                {
                    Process.Start(new ProcessStartInfo(Application.ExecutablePath,
                        $"--dir \"{dir.TrimEnd('\\')}\" {restartArgs}") { Verb = "runas", UseShellExecute = true });
                    Close();
                }
                catch (Exception) { }
            }
            return false;
        }

        void OnInstallClicked()
        {
            if (installed)
            {
                try { Process.Start(new ProcessStartInfo(ModFiles.LauncherExe(Dir)) { UseShellExecute = true, WorkingDirectory = ModFiles.LauncherDir(Dir) }); }
                catch (Exception e) { AddLog("Couldn't start the launcher: " + e.Message, Theme.Bad); return; }
                Close();
                return;
            }
            var dir = Dir;
            if (!GamePaths.IsValidHla(dir) || !EnsureWritable(dir,
                    $"--no-novr {(shortcutCheck.Checked ? "" : "--no-shortcut")} --auto{(update ? " --update" : "")}")) return;
            var opts = new InstallOptions { GameDir = dir, InstallNoVR = false, DesktopShortcut = shortcutCheck.Checked };
            Run(core => core.Install(opts, cancel.Token), ok =>
            {
                if (!ok) return;
                installed = true;
                installButton.Text = "OPEN ALYX MULTIPLAYER";
                installButton.Enabled = true;
                // updating from the launcher: straight back to it
                if (update) OnInstallClicked();
            });
        }

        void OnUninstallClicked()
        {
            var dir = Dir;
            if (!GamePaths.IsValidHla(dir)) return;
            if (!ConfirmForm.Ask(this, "Remove AlyxMP?", "Half-Life: Alyx goes back to how it was. Your saves stay.", "YES, REMOVE")) return;
            bool removeNoVR = ModFiles.NoVRInstalled(dir) &&
                ConfirmForm.Ask(this, "Also remove HLA NoVR?", "It's the mode for playing without a headset.", "YES, REMOVE", "NO, KEEP IT");
            Uninstall(dir, removeNoVR);
        }

        /// <summary>Asked and answered already (here, or before setup restarted as administrator).</summary>
        void Uninstall(string dir, bool removeNoVR)
        {
            if (!GamePaths.IsValidHla(dir) || !EnsureWritable(dir, "--uninstall" + (removeNoVR ? " --remove-novr" : ""))) return;
            Run(core => core.Uninstall(dir, removeNoVR), ok => { installed = false; CheckDir(); });
        }

        void Run(Action<InstallerCore> work, Action<bool> done)
        {
            busy = true;
            cancel = new CancellationTokenSource();
            installButton.Enabled = uninstallButton.Enabled = browseButton.Enabled = dirBox.Enabled = false;
            shortcutCheck.Enabled = false;
            var core = new InstallerCore();
            core.Log += msg => Ui(() => AddLog(msg, Theme.Text));
            core.Progress += (f, text) => Ui(() =>
            {
                progress.Value = (int)(f * 1000);
                progressLabel.Text = text;
            });
            Task.Run(() =>
            {
                bool ok = false;
                try
                {
                    work(core);
                    ok = true;
                }
                catch (OperationCanceledException) { Ui(() => AddLog("Cancelled.", Theme.Bad)); }
                catch (Exception e) { Ui(() => { AddLog(e.Message, Theme.Bad); progressLabel.Text = "Something went wrong - see above."; }); }
                Ui(() =>
                {
                    busy = false;
                    browseButton.Enabled = dirBox.Enabled = true;
                    shortcutCheck.Enabled = true;
                    CheckDir();
                    done(ok);
                });
            });
        }

        void AddLog(string text, Color color) => Theme.AppendLine(logBox, text, color);

        void Ui(Action a)
        {
            if (IsDisposed || !IsHandleCreated) return;
            try { BeginInvoke(a); } catch (Exception) { }
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (busy)
            {
                if (!ConfirmForm.Ask(this, "Cancel setup?", "It's still working. If you stop now, run it again before you play.", "YES, CANCEL", "NO, KEEP GOING"))
                {
                    e.Cancel = true;
                    return;
                }
                cancel?.Cancel();
            }
            base.OnFormClosing(e);
        }
    }
}
