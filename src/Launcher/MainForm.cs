using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Net;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace AlyxMP
{
    sealed class MainForm : Form
    {
        readonly string hla;
        readonly Settings settings;
        readonly GameLink game;
        readonly Session session;

        readonly TextBox nameBox = Theme.TextBox();
        readonly TextBox portBox = Theme.TextBox();
        readonly TextBox hostPwBox = Theme.TextBox();
        readonly CheckBox upnpCheck = Theme.Check("Open my router's port (UPnP)");
        readonly CheckBox lanCheck = Theme.Check("Show on my network");
        readonly ListBox lanList = new ListBox();
        readonly Label lanHint = Theme.Label("Games on your network - double-click to join:", Theme.Ui, Theme.Muted);
        int hostPort;                 // what we're hosting with, for the network announcement
        bool hostHasPassword;
        DateTime nextAnnounce;
        readonly Button hostButton = Theme.Button("START HOSTING", true);
        readonly Label shareLabel = Theme.Label("", Theme.UiBold, Theme.Accent);
        readonly Button copyButton = Theme.Button("COPY");
        readonly LinkLabel publicIpLink = new LinkLabel { Text = "show my public IP", AutoSize = true };
        readonly TextBox joinBox = Theme.TextBox();
        readonly TextBox joinPwBox = Theme.TextBox();
        readonly Button joinButton = Theme.Button("JOIN", true);
        readonly Button launchButton = Theme.Button(LaunchText, true);
        const string LaunchText = "LAUNCH HALF-LIFE: ALYX";
        readonly Label runningLabel = Theme.Label("", Theme.Big, Theme.Good);
        readonly Label runningDetail = Theme.Label("", Theme.Ui, Theme.Muted);
        DateTime waitingSince = DateTime.UtcNow;
        bool wasLinked;
        readonly Button leaveButton = Theme.Button("LEAVE");
        readonly ListView playerList = new ListView();
        // in a session: what helps while playing, in big buttons (they're pressed through SteamVR's desktop view)
        readonly Button goToButton = Theme.Button("GO TO THEM", true);
        readonly Button bringButton = Theme.Button("BRING HERE");
        readonly Button sendWorldButton = Theme.Button("SEND MY WORLD TO GUEST");
        readonly Button checkpointButton = Theme.Button("RESTART CHECKPOINT");
        readonly Button reloadButton = Theme.Button("RELOAD HOST'S WORLD");
        // shown before a session, and during one (as the host, as a guest)
        readonly Panel nameSection = Theme.Section("", new Rectangle(20, 92, 410, 42));
        readonly Panel hostSection = Theme.Section("Host a game", new Rectangle(20, 144, 410, 134));
        readonly Panel joinSection = Theme.Section("Join a game", new Rectangle(20, 288, 410, 228));
        readonly Panel playSection = Theme.Section("In game", new Rectangle(20, 92, 410, 304));
        readonly Panel shareSection = Theme.Section("Join address", new Rectangle(20, 406, 410, 110));
        readonly Button lanModeButton = Theme.Button("LAN: Auto");
        readonly CheckBox debugCheck = Theme.Check("DEBUG LOG");
        readonly Panel debugBox = new Panel { BackColor = Theme.PanelHi, Cursor = Cursors.Hand };
        readonly Button saveLogsButton = Theme.Button("SAVE LOGS");
        readonly Button markButton = Theme.Button("MARK PROBLEM");
        readonly LinkLabel resetLink = new LinkLabel { Text = "reset to defaults", AutoSize = false };
        bool savingLogs;
        readonly ToolTip tips = new ToolTip();
        int selectedId;               // the player picked in the list (the list is rebuilt as pings change)
        readonly RichTextBox logBox = Theme.LogBox();
        readonly Label sessionStatus = Theme.Label("", Theme.UiBold);
        readonly Timer refresh = new Timer { Interval = 500 };
        readonly Label version = Theme.Label("v" + ModFiles.Label, Theme.Ui, Theme.Muted);
        readonly Panel updateBanner = new Panel { Visible = false };
        readonly Label updateLabel = Theme.Label("", Theme.UiBold, Theme.Accent);
        readonly Button updateButton = Theme.Button("UPDATE", true);

        readonly StartupAction startup;
        readonly MenuKeys menuKeys;
        int mappedPort;
        volatile int hostRun;            // which hosting it is: the router may answer after it has ended
        Task closingPort;
        bool fillingLan;                 // the list is being filled again: not the player picking a game
        string shareAddress;
        string joinCode;
        bool suppressAutoLaunch;

        // updates (Updater)
        List<Release> releases = new List<Release>();
        Release newer;
        string updateError;
        bool checking, updating;
        Version autoTried;
        DateTime nextUpdateCheck;

        public MainForm(string hla, Settings settings, GameLink game, StartupAction startup)
        {
            this.startup = startup ?? new StartupAction();
            this.hla = hla;
            this.settings = settings;
            this.game = game;
            session = new Session(game, hla) { Prefs = settings };

            Text = "Alyx Multiplayer";
            Theme.Apply(this);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }

            BuildLayout();
            Theme.ScaleLayout(this, new Size(900, 634));
            // (the last column takes what's left: a gap in the header would show white)
            int used = 0;
            foreach (ColumnHeader col in playerList.Columns)
                used += col.Width = col.Index < playerList.Columns.Count - 1 ? Theme.Px(col.Width) : playerList.Width - used;
            debugCheck.Location = new Point((debugBox.Width - debugCheck.Width) / 2, (debugBox.Height - debugCheck.Height) / 2);
            LoadSettings();

            game.Log += msg => Ui(() => AddLog(msg, Theme.Muted));
            session.Log += msg => Ui(() => AddLog(msg, Theme.Text));
            session.Trace += PlayLogs.Write;
            // (nothing here sends chat any more, but another launcher may)
            session.Chat += (name, text) => Ui(() => AddLog($"{name}: {text}", Theme.Text));
            session.Changed += () => Ui(RefreshState);
            Lan.Listen(msg => Ui(() => AddLog(msg, Theme.Muted)));
            refresh.Tick += (s, e) => RefreshState();
            refresh.Start();
            // the in-game settings menu: ESC opens it (NoVR, in a level), the switches flipped in it are kept here
            menuKeys = new MenuKeys(() => game.InLevel && !game.IsVR, () => game.Send("amp_menu"));
            game.Menu += open => Ui(() => menuKeys.SetOpen(open));
            game.Setting += (key, value) => Ui(() =>
            {
                if (settings.SetFromGame(key, value) && key == "autoreload") OnSettingChanged(key);
            });
            // the in-game menu's buttons: the same as the ones here
            game.MenuAction += act => Ui(() =>
            {
                switch (act)
                {
                    case "save": session.SaveGame(); break;
                    case "syncall":
                    case "resync": session.Resync(); break;
                    case "stophost":
                    case "leave": if (session.Active) LeaveSession(); break;
                }
            });

            PlayLogs.Write($"---- launcher started: AlyxMP {ModFiles.Label}, build {PlayLogs.BuildId(hla)} ----");
            AddLog($"AlyxMP {ModFiles.Label} - Half-Life: Alyx at {hla}", Theme.Muted);
            if (!ModFiles.ModInstalled(hla))
                AddLog("AlyxMP's game files are missing. Run AlyxMP-Setup.exe again.", Theme.Bad);
            RefreshState();
            Shown += (s, e) =>
            {
                RunStartupAction();
                CheckForUpdates(null);
            };
        }

        /// <summary>A switch that changes game files was flipped in the in-game settings menu.</summary>
        void OnSettingChanged(string what)
        {
            session.ApplyPrefs();
            try
            {
                // these change game files, which the game reads when it starts
                if (ModFiles.NoVRInstalled(hla))
                {
                    ModFiles.SetAutoReload(hla, settings.AutoReload);
                    ModFiles.EnsureHud(hla);
                }
            }
            catch (Exception e)
            {
                AddLog("Couldn't change the game files: " + e.Message, Theme.Bad);
            }
        }

        void RunStartupAction()
        {
            var a = startup;
            if (!string.IsNullOrWhiteSpace(a.Name)) nameBox.Text = a.Name;
            if (a.NoUpnp) upnpCheck.Checked = false;
            suppressAutoLaunch = a.NoLaunch;
            if (a.HostPort > 0)
            {
                portBox.Text = a.HostPort.ToString();
                if (a.Password != null) hostPwBox.Text = a.Password;
                StartHosting();
            }
            else if (!string.IsNullOrWhiteSpace(a.Join))
            {
                joinBox.Text = a.Join;
                if (a.Password != null) joinPwBox.Text = a.Password;
                DoJoin();
            }
        }

        // ------------------------------------------------------------------ layout

        void BuildLayout()
        {
            var title = Theme.Label("ALYX MULTIPLAYER", Theme.Title, Theme.Accent);
            title.Location = new Point(18, 10);
            version.AutoSize = false;
            version.TextAlign = ContentAlignment.TopRight;
            version.SetBounds(730, 14, 150, 18);      // (top right; beside the update banner when that shows)

            // shown when a newer version is out
            updateBanner.SetBounds(560, 8, 320, 44);
            updateBanner.BackColor = Color.FromArgb(62, 46, 16);
            updateBanner.Paint += (s, e) =>
            {
                using (var pen = new Pen(Theme.AccentDim))
                    e.Graphics.DrawRectangle(pen, 0, 0, updateBanner.Width - 1, updateBanner.Height - 1);
            };
            updateLabel.Location = new Point(10, 6);
            var whatsNew = new LinkLabel { Text = "what's new", AutoSize = true, Location = new Point(10, 24) };
            StyleLink(whatsNew);
            whatsNew.LinkClicked += (s, e) => ShowUpdates();
            updateButton.SetBounds(216, 7, 94, 30);
            updateButton.Click += (s, e) => StartUpdate(false);
            updateBanner.Controls.AddRange(new Control[] { updateLabel, whatsNew, updateButton });
            Controls.Add(updateBanner);
            sessionStatus.Location = new Point(18, 58);
            Controls.AddRange(new Control[] { title, version, sessionStatus });

            // left, before a session: who you are, host, join
            var nameLabel = Theme.Label("YOUR NAME", Theme.Header, Theme.Accent);
            nameLabel.Location = new Point(14, 13);
            nameBox.SetBounds(110, 10, 286, 22);
            nameBox.MaxLength = 20;
            nameSection.Controls.AddRange(new Control[] { nameLabel, nameBox });

            var portLabel = Theme.Label("Port");
            portLabel.Location = new Point(14, 34);
            portBox.SetBounds(50, 31, 64, 22);
            var pwLabel = Theme.Label("Password (optional)");
            pwLabel.Location = new Point(130, 34);
            hostPwBox.SetBounds(250, 31, 146, 22);
            upnpCheck.Location = new Point(14, 60);
            lanCheck.Location = new Point(236, 60);
            tips.SetToolTip(upnpCheck, "Asks your router to open the port, so friends can join over the internet.");
            tips.SetToolTip(lanCheck, "Lists your game for other launchers on your home network, so they can join without " +
                "typing the address. Anyone on your network can see the join code.");
            hostButton.SetBounds(14, 86, 382, 38);
            hostButton.Click += (s, e) => StartHosting();
            hostSection.Controls.AddRange(new Control[] { portLabel, portBox, pwLabel, hostPwBox, upnpCheck, lanCheck, hostButton });

            lanHint.Location = new Point(14, 28);
            lanList.SetBounds(14, 46, 382, 104);
            lanList.BorderStyle = BorderStyle.None;
            lanList.BackColor = Theme.Field;
            lanList.ForeColor = Theme.Text;
            lanList.Font = Theme.Ui;
            lanList.IntegralHeight = false;
            lanList.SelectedIndexChanged += (s, e) =>
            {
                if (!fillingLan && lanList.SelectedItem is LanGame g) joinBox.Text = g.Address;
            };
            lanList.DoubleClick += (s, e) => { if (lanList.SelectedItem is LanGame g) JoinLan(g); };
            var addrLabel = Theme.Label("Address");
            addrLabel.Location = new Point(14, 163);
            joinBox.SetBounds(80, 160, 316, 22);
            var jpwLabel = Theme.Label("Password");
            jpwLabel.Location = new Point(14, 196);
            joinPwBox.SetBounds(80, 193, 150, 22);
            joinButton.SetBounds(246, 188, 150, 32);
            joinButton.Click += (s, e) => DoJoin();
            joinBox.KeyDown += (s, e) => { if (e.KeyCode == Keys.Enter) { e.SuppressKeyPress = true; DoJoin(); } };
            joinSection.Controls.AddRange(new Control[] { lanHint, lanList, addrLabel, joinBox, jpwLabel, joinPwBox, joinButton });

            // left, in a session: the host's buttons or the guest's (RefreshButtons), in one column
            foreach (var b in new[] { bringButton, sendWorldButton, checkpointButton, reloadButton }) b.Font = Theme.Big;
            goToButton.SetBounds(14, 28, 382, 60);
            goToButton.Click += (s, e) => { var p = Target(); if (p != null) session.GoTo(p.Id); };
            tips.SetToolTip(goToButton, "Teleports you next to the other player (with more than one, pick them in the list).");
            bringButton.SetBounds(14, 96, 382, 60);
            bringButton.Click += (s, e) =>
            {
                var p = Target();
                if (p != null) session.Bring(p.Id); else session.BringAll();
            };
            tips.SetToolTip(bringButton, "Teleports the other player next to you: the one picked in the list, or everyone.");
            sendWorldButton.SetBounds(14, 164, 382, 60);
            sendWorldButton.Click += (s, e) => ConfirmSendWorld();
            tips.SetToolTip(sendWorldButton, "Saves your world and loads it in their game, if theirs got out of step.");
            checkpointButton.SetBounds(14, 232, 382, 60);
            checkpointButton.Click += (s, e) => ConfirmCheckpoint();
            tips.SetToolTip(checkpointButton, "Everyone back to your last checkpoint (autosave).");
            reloadButton.SetBounds(14, 96, 382, 60);
            reloadButton.Click += (s, e) => session.Stuck();
            tips.SetToolTip(reloadButton, "Loads the host's world again and puts you next to them: if you're stuck, or yours got out of step.");
            playSection.Controls.AddRange(new Control[] { goToButton, bringButton, sendWorldButton, checkpointButton, reloadButton });

            shareLabel.Location = new Point(14, 32);
            copyButton.SetBounds(296, 64, 100, 34);
            copyButton.Visible = false;
            copyButton.Click += (s, e) => { if (shareAddress != null) Clipboard.SetText(shareAddress); };
            publicIpLink.Location = new Point(14, 74);
            StyleLink(publicIpLink);
            publicIpLink.Visible = false;
            publicIpLink.LinkClicked += (s, e) => ShowPublicIp();
            shareSection.Controls.AddRange(new Control[] { shareLabel, copyButton, publicIpLink });

            // left, always: the game itself, and the way out (RefreshButtons places them)
            var gameBox = Theme.Section("Game", new Rectangle(20, 526, 410, 88));
            launchButton.SetBounds(14, 30, 382, 44);
            launchButton.Click += (s, e) => LaunchGame();
            runningLabel.Location = new Point(12, 32);
            runningDetail.Location = new Point(12, 54);
            leaveButton.Font = Theme.Big;
            leaveButton.SetBounds(210, 30, 186, 44);
            leaveButton.Click += (s, e) => { if (ConfirmLeave()) LeaveSession(); };
            gameBox.Controls.AddRange(new Control[] { launchButton, runningLabel, runningDetail, leaveButton });
            Controls.AddRange(new Control[] { nameSection, hostSection, joinSection, playSection, shareSection, gameBox });

            // right: players, log, settings
            lanModeButton.SetBounds(14, 34, 126, 36);
            lanModeButton.Click += (s, e) =>
            {
                settings.LanMode = settings.LanMode == "auto" ? "on" : settings.LanMode == "on" ? "off" : "auto";
                ShowLanMode();
                settings.Save();
                session.ApplyLanMode();
            };
            tips.SetToolTip(lanModeButton, "LAN mode shows other players closer to live, with more frequent updates. Click to " +
                "switch: Auto (on while everyone's ping is under 15 ms, as on a home network), On, or Off. Takes " +
                "effect straight away; the log says when it switches.");
            // a box like the buttons beside it, all of it clickable
            debugBox.SetBounds(152, 34, 126, 36);
            debugCheck.Font = Theme.UiBold;
            debugBox.Controls.Add(debugCheck);
            debugBox.Paint += (s, e) =>
            {
                using (var pen = new Pen(Theme.Border)) e.Graphics.DrawRectangle(pen, 0, 0, debugBox.Width - 1, debugBox.Height - 1);
            };
            debugBox.Click += (s, e) => debugCheck.Checked = !debugCheck.Checked;
            foreach (var c in new Control[] { debugBox, debugCheck })
            {
                c.MouseEnter += (s, e) => debugBox.BackColor = Color.FromArgb(84, 85, 79);
                c.MouseLeave += (s, e) => debugBox.BackColor = Theme.PanelHi;
            }
            foreach (var c in new Control[] { debugBox, debugCheck }) tips.SetToolTip(c, "Records everything AlyxMP syncs in the game's console log, for bug reports. " +
                "Takes effect the next time you launch.");
            saveLogsButton.SetBounds(290, 34, 126, 36);
            saveLogsButton.Click += (s, e) => SaveLogs();
            tips.SetToolTip(saveLogsButton, "Copies the game's console log and this launcher's log into a folder on your " +
                "desktop, ready to send.");
            var settingsBox = Theme.Section("Settings", new Rectangle(450, 526, 430, 88));
            resetLink.SetBounds(276, 6, 140, 18);
            resetLink.TextAlign = ContentAlignment.TopRight;
            StyleLink(resetLink);
            resetLink.LinkClicked += (s, e) => ConfirmReset();
            settingsBox.Controls.AddRange(new Control[] { lanModeButton, debugBox, saveLogsButton, resetLink });
            Controls.Add(settingsBox);

            // players
            var playersBox = Theme.Section("Players", new Rectangle(450, 92, 430, 170));
            playerList.SetBounds(10, 26, 410, 134);
            playerList.MultiSelect = false;
            playerList.HideSelection = false;
            playerList.SelectedIndexChanged += (s, e) =>
            {
                if (playerList.SelectedItems.Count > 0 && playerList.SelectedItems[0].Tag is PlayerView sel) selectedId = sel.Id;
                RefreshButtons();
            };
            playerList.View = View.Details;
            playerList.FullRowSelect = true;
            playerList.HeaderStyle = ColumnHeaderStyle.Nonclickable;
            playerList.BorderStyle = BorderStyle.None;
            playerList.BackColor = Theme.Field;
            playerList.ForeColor = Theme.Text;
            playerList.OwnerDraw = true;
            playerList.Columns.Add("Name", 190);
            playerList.Columns.Add("Level", 150);
            playerList.Columns.Add("Ping", 66);
            playerList.DrawColumnHeader += (s, e) =>
            {
                using (var b = new SolidBrush(Theme.PanelHi)) e.Graphics.FillRectangle(b, e.Bounds);
                TextRenderer.DrawText(e.Graphics, e.Header.Text, Theme.UiBold, Rectangle.Inflate(e.Bounds, -4, 0), Theme.Accent,
                    TextFormatFlags.VerticalCenter | TextFormatFlags.Left);
            };
            playerList.DrawItem += (s, e) => { };
            playerList.DrawSubItem += (s, e) =>
            {
                var color = e.ColumnIndex == 0 && e.Item.Tag is PlayerView pv && pv.IsYou ? Theme.Accent : Theme.Text;
                TextRenderer.DrawText(e.Graphics, e.SubItem.Text, Theme.Ui, Rectangle.Inflate(e.Bounds, -4, 0), color,
                    TextFormatFlags.VerticalCenter | TextFormatFlags.Left | TextFormatFlags.EndEllipsis);
            };
            playersBox.Controls.Add(playerList);
            Controls.Add(playersBox);

            // log
            var log = Theme.Section("Log", new Rectangle(450, 272, 430, 244));
            logBox.SetBounds(10, 26, 410, 208);
            log.Controls.Add(logBox);
            // (in a session, under the log: RefreshButtons)
            markButton.Font = Theme.Big;
            markButton.SetBounds(10, 190, 410, 44);
            markButton.Click += (s, e) => session.Mark();
            tips.SetToolTip(markButton, "Press it when something just went wrong: it marks the moment in both players' logs.");
            log.Controls.Add(markButton);
            Controls.Add(log);
        }

        static void StyleLink(LinkLabel link)
        {
            link.LinkColor = Theme.Accent;
            link.ActiveLinkColor = Theme.Text;
            link.BackColor = Color.Transparent;
        }

        void LoadSettings()
        {
            nameBox.Text = settings.Name;
            portBox.Text = settings.Port.ToString();
            upnpCheck.Checked = settings.Upnp;
            lanCheck.Checked = settings.LanShow;
            ShowLanMode();
            debugCheck.Checked = settings.DebugLog;
            joinBox.Text = settings.JoinAddress;
        }

        void ConfirmReset()
        {
            var d = new Settings();
            if (ConfirmForm.Ask(this, "Reset to defaults?", $"Port {d.Port}, router port closed, shown on your network, LAN Auto, " +
                    "Debug log off. Your name and the address you join stay.", "YES, RESET") && !session.Active) ResetDefaults();
        }

        /// <summary>The launcher's own options, as a new install has them. Name, address and hand-made settings stay.</summary>
        void ResetDefaults()
        {
            var d = new Settings();
            portBox.Text = d.Port.ToString();
            upnpCheck.Checked = d.Upnp;
            lanCheck.Checked = d.LanShow;
            debugCheck.Checked = d.DebugLog;
            settings.LanMode = d.LanMode;
            ShowLanMode();
            SaveSettings();
            session.ApplyLanMode();
            AddLog("Settings are back to their defaults.", Theme.Text);
        }

        void ShowLanMode()
        {
            lanModeButton.Text = settings.LanMode == "on" ? "LAN: ON" : settings.LanMode == "off" ? "LAN: OFF" : "LAN: AUTO";
        }

        void SaveSettings()
        {
            settings.Name = nameBox.Text.Trim();
            if (int.TryParse(portBox.Text, out var port) && port > 0 && port < 65536) settings.Port = port;
            settings.Upnp = upnpCheck.Checked;
            settings.LanShow = lanCheck.Checked;
            settings.DebugLog = debugCheck.Checked;
            settings.JoinAddress = joinBox.Text.Trim();
            settings.Save();
        }

        // ------------------------------------------------------------------ actions

        void StartHosting()
        {
            if (session.Active) return;
            if (!int.TryParse(portBox.Text, out var port) || port < 1 || port > 65535)
            {
                AddLog("Enter a port number between 1 and 65535.", Theme.Bad);
                return;
            }
            SaveSettings();
            joinCode = JoinProof.NewCode();
            session.Host(nameBox.Text, port, hostPwBox.Text, joinCode);
            hostPort = port;
            hostHasPassword = hostPwBox.Text.Length > 0;
            var lan = Upnp.LocalIp();
            ShowShare($"{lan}:{port}", IsPrivate(lan) ? "Same network: " : "Friends join with: ");
            if (upnpCheck.Checked)
            {
                AddLog("Asking your router to open port " + port + "...", Theme.Muted);
                var run = hostRun;
                Task.Run(() =>
                {
                    var ip = Upnp.Open(port, out var error);
                    if (run != hostRun)
                    {
                        if (ip != null) Upnp.Close(port);
                        return;
                    }
                    Ui(() =>
                    {
                        if (run != hostRun)
                        {
                            if (ip != null) Task.Run(() => Upnp.Close(port));
                            return;
                        }
                        if (ip != null) mappedPort = port;      // (open, whether or not it told us its address)
                        if (ip != null && ip != "?")
                        {
                            ShowShare($"{ip}:{port}", "Friends join with: ");
                            AddLog($"Port {port} is open. Friends can join with {ip}:{port}", Theme.Good);
                        }
                        else
                        {
                            AddLog($"Couldn't open the port automatically ({error ?? "no external IP"}). " +
                                   $"Forward TCP port {port} to {lan} in your router, or play over a VPN like Tailscale/ZeroTier/Radmin.", Theme.Bad);
                            publicIpLink.Visible = true;
                        }
                    });
                });
            }
            else
            {
                AddLog($"Friends on your network can join with {lan}:{port}. For internet play forward TCP port {port} to this PC.", Theme.Muted);
                publicIpLink.Visible = true;
            }
            if (!GamePaths.GameRunning() && !suppressAutoLaunch) LaunchGame();
        }

        static bool IsPrivate(string ip)
        {
            var p = ip.Split('.');
            if (p.Length != 4 || !int.TryParse(p[0], out var a) || !int.TryParse(p[1], out var b)) return true;
            return a == 10 || a == 127 || (a == 192 && b == 168) || (a == 172 && b >= 16 && b <= 31) || (a == 100 && b >= 64 && b <= 127);
        }

        void ShowShare(string address, string prefix)
        {
            // the join code goes with the address: without it nobody gets in
            shareAddress = joinCode != null ? address + "#" + joinCode : address;
            shareLabel.Text = prefix + shareAddress;
            copyButton.Visible = true;
        }

        void ShowPublicIp()
        {
            publicIpLink.Enabled = false;
            Task.Run(() =>
            {
                string ip = null;
                try
                {
                    ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
                    using (var wc = new WebClient()) ip = wc.DownloadString("https://api.ipify.org").Trim();
                }
                catch (Exception) { }
                Ui(() =>
                {
                    publicIpLink.Enabled = true;
                    if (ip == null) { AddLog("Couldn't look up your public IP.", Theme.Bad); return; }
                    publicIpLink.Visible = false;
                    ShowShare($"{ip}:{settings.Port}", "Internet: ");
                    AddLog($"Your public address is {ip}:{settings.Port} (works once the port is forwarded).", Theme.Muted);
                });
            });
        }

        void DoJoin()
        {
            if (session.Active)
            {
                AddLog("Leave the current session first.", Theme.Bad);
                return;
            }
            SaveSettings();
            session.Join(nameBox.Text, joinBox.Text, joinPwBox.Text);
            if (!GamePaths.GameRunning() && !suppressAutoLaunch) LaunchGame();
        }

        void JoinLan(LanGame g)
        {
            if (!g.Compatible)
            {
                AddLog($"{g.Host.Replace('_', ' ')} is running a different version of AlyxMP - you both need the same one.", Theme.Bad);
                return;
            }
            joinBox.Text = g.Address;
            if (g.Password && joinPwBox.Text.Length == 0)
            {
                AddLog("This game needs a password: type it, then press Join.", Theme.Text);
                joinPwBox.Focus();
                return;
            }
            DoJoin();
        }

        /// <summary>Every half second: announce our hosted game, and show the games others announce.</summary>
        void RefreshLan()
        {
            var now = DateTime.UtcNow;
            if (session.Active && session.IsHost && lanCheck.Checked && joinCode != null && now >= nextAnnounce)
            {
                nextAnnounce = now.AddSeconds(1);
                var p = session.Players;
                var map = game.Map == "startup" ? null : game.Map;
                string name = nameBox.Text, code = joinCode;
                int port = hostPort;
                bool pw = hostHasPassword;
                Task.Run(() => Lan.Announce(name, map, p.Count, Session.MaxPlayers, pw, port, code));
            }
            // (in a session the list has nothing to offer)
            var games = session.Active ? new List<LanGame>() : Lan.Games();
            var shown = lanList.Items.Cast<LanGame>().ToList();
            if (shown.Count != games.Count || shown.Where((g, i) => g.Key != games[i].Key || g.ToString() != games[i].ToString()).Any())
            {
                var old = lanList.SelectedItem as LanGame;
                var keep = old?.Key;
                // (the address follows the picked game, unless the player typed another since)
                bool follow = old != null && joinBox.Text == old.Address;
                fillingLan = true;
                lanList.BeginUpdate();
                lanList.Items.Clear();
                foreach (var g in games)
                {
                    lanList.Items.Add(g);
                    if (g.Key != keep) continue;
                    lanList.SelectedItem = g;
                    if (follow) joinBox.Text = g.Address;
                }
                lanList.EndUpdate();
                fillingLan = false;
            }
            lanHint.Text = session.Active ? "" : games.Count == 0
                ? "Looking for games on your network..."
                : "Games on your network - double-click to join:";
        }

        void LeaveSession()
        {
            session.Stop();
            hostRun++;
            if (mappedPort != 0)
            {
                var p = mappedPort;
                mappedPort = 0;
                closingPort = Task.Run(() => Upnp.Close(p));
            }
            shareLabel.Text = "";
            shareAddress = null;
            joinCode = null;
            copyButton.Visible = false;
            publicIpLink.Visible = false;
        }

        void LaunchGame()
        {
            if (GamePaths.GameRunning())
            {
                if (!game.Connected)
                    AddLog("Half-Life: Alyx is already running but wasn't started from here, so AlyxMP can't talk to it. Close the game and press Launch.", Theme.Bad);
                else
                    AddLog("The game is already running.", Theme.Muted);
                return;
            }
            SaveSettings();
            try
            {
                if (ModFiles.ModInstalled(hla)) ModFiles.EnsureHook(hla);
                if (ModFiles.NoVRInstalled(hla))
                {
                    ModFiles.EnsureNoVRSearchPaths(hla);
                    ModFiles.EnsureNoVRUseHook(hla);
                    ModFiles.EnsureHud(hla);
                    ModFiles.SetAutoReload(hla, settings.AutoReload);
                }
            }
            catch (Exception e)
            {
                AddLog("Couldn't check the game files: " + e.Message, Theme.Bad);
            }
            var screen = Screen.PrimaryScreen.Bounds;
            var opts = new LaunchOptions
            {
                NoVR = false,             // this build always starts the game in VR
                Width = screen.Width,
                Height = screen.Height,
                VConPort = settings.VConPort,
                Extra = settings.LaunchExtras(),
            };
            try
            {
                var args = GameLink.Launch(hla, opts);
                AddLog("Starting Half-Life: Alyx " + args, Theme.Muted);
            }
            catch (Exception e)
            {
                AddLog("Couldn't start the game through Steam: " + e.Message, Theme.Bad);
            }
        }

        /// <summary>
        /// Copies the game's console log (written with -condebug, which the Debug log box adds) and this launcher's
        /// log into a new folder on the desktop, then opens it, so a play session's logs are one folder to send.
        /// Only the last session, without addresses and the like (PlayLogs).
        /// </summary>
        void SaveLogs()
        {
            if (savingLogs) return;
            savingLogs = true;
            saveLogsButton.Enabled = false;
            var role = !session.Active ? "offline" : session.IsHost ? "host" : "guest";
            var who = new string((nameBox.Text.Trim().Length > 0 ? nameBox.Text.Trim() : "player")
                .Where(c => char.IsLetterOrDigit(c) || c == '-' || c == '_').Take(24).ToArray());
            var folder = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
                "AlyxMP logs", $"{DateTime.Now:yyyy-MM-dd_HHmm}_{role}_{(who.Length > 0 ? who : "player")}");
            Task.Run(() =>
            {
                System.IO.Directory.CreateDirectory(folder);
                if (System.IO.File.Exists(PlayLogs.FilePath))
                    PlayLogs.CopyLastSession(PlayLogs.FilePath, System.IO.Path.Combine(folder, "launcher.log"), line => false);
                var console = FindConsoleLog(hla);
                if (console == null) return (string)null;
                // (without the lines the game repeats every frame)
                PlayLogs.CopyLastSession(console, System.IO.Path.Combine(folder, "console.log"), NoisyConsoleLine);
                return console;
            }).ContinueWith(t => Ui(() =>
            {
                savingLogs = false;
                saveLogsButton.Enabled = true;
                if (t.IsFaulted)
                {
                    AddLog("Couldn't save the logs: " + t.Exception.GetBaseException().Message, Theme.Bad);
                    return;
                }
                if (t.Result == null)
                    AddLog("Saved this launcher's log, but found no game console log. Tick \"Debug log\", launch and play, " +
                        "then press Save logs again.", Theme.Bad);
                else
                    AddLog("Saved the game's console log (" + t.Result + ") and this launcher's log.", Theme.Text);
                AddLog("Logs are in " + folder, Theme.Accent);
                try { System.Diagnostics.Process.Start("explorer.exe", "\"" + folder + "\""); } catch (Exception) { }
            }));
        }

        /// <summary>
        /// Lines the game prints over and over that say nothing about a session. With HP Reverb controllers the
        /// game prints "[VR] Unknown controller type name 'hpmotioncontroller'" several times a frame: most of a
        /// session's log (first two sessions, December 2026).
        /// </summary>
        static readonly string[] NoisyConsoleText = { "[VR] Unknown controller type name" };

        internal static bool NoisyConsoleLine(string line)
        {
            foreach (var s in NoisyConsoleText)
                if (line.IndexOf(s, StringComparison.Ordinal) >= 0) return true;
            return false;
        }

        /// <summary>
        /// The console log -condebug writes. Where Half-Life: Alyx puts it isn't documented, so look in the
        /// likely places, then anywhere under game\, and take the newest.
        /// </summary>
        static string FindConsoleLog(string hla)
        {
            if (string.IsNullOrEmpty(hla)) return null;
            var found = new List<System.IO.FileInfo>();
            foreach (var p in new[]
            {
                System.IO.Path.Combine(hla, "game", "hlvr", "console.log"),
                System.IO.Path.Combine(hla, "game", "console.log"),
                System.IO.Path.Combine(hla, "game", "bin", "win64", "console.log"),
                System.IO.Path.Combine(hla, "console.log"),
            })
                if (System.IO.File.Exists(p)) found.Add(new System.IO.FileInfo(p));
            if (found.Count == 0)
            {
                try
                {
                    foreach (var p in System.IO.Directory.EnumerateFiles(System.IO.Path.Combine(hla, "game"), "console.log",
                        System.IO.SearchOption.AllDirectories))
                        found.Add(new System.IO.FileInfo(p));
                }
                catch (Exception) { }
            }
            return found.OrderByDescending(f => f.LastWriteTimeUtc).Select(f => f.FullName).FirstOrDefault();
        }

        // ------------------------------------------------------------------ updates

        /// <summary>Asks GitHub for the versions out there (in the background), then runs <paramref name="then"/>.</summary>
        void CheckForUpdates(Action then)
        {
            if (checking) return;
            checking = true;
            nextUpdateCheck = DateTime.UtcNow.AddMinutes(30);
            Task.Run(() =>
            {
                List<Release> list = null;
                string error = null;
                try { list = Updater.FetchReleases(); }
                catch (Exception e) { error = e.Message; }
                Ui(() =>
                {
                    checking = false;
                    if (list != null)
                    {
                        releases = list;
                        updateError = null;
                        var found = Updater.Newer(list);
                        if (found != null && (newer == null || found.Version != newer.Version))
                            AddLog($"AlyxMP v{found.Version} is out." + (settings.AutoUpdate
                                ? " It installs by itself once the game is closed and you're not in a session."
                                : " Press Update at the top to install it."), Theme.Accent);
                        newer = found;
                    }
                    else updateError = error;
                    ShowUpdateBanner();
                    then?.Invoke();
                });
            });
        }

        void ShowUpdateBanner()
        {
            updateBanner.Visible = newer != null;
            version.Left = (newer != null ? updateBanner.Left - Theme.Px(10) : updateBanner.Right) - version.Width;
            if (newer == null || updating) return;
            updateLabel.Text = "UPDATE AVAILABLE: v" + newer.Version;
            updateButton.Enabled = true;
        }

        /// <summary>The banner's "what's new" (it only shows when there's a newer version).</summary>
        void ShowUpdates()
        {
            using (var f = new UpdatesForm(settings, releases, newer, updateError, () => StartUpdate(false)))
                f.ShowDialog(this);
        }

        /// <summary>Automatic updates: install the new version when nothing is going on.</summary>
        void MaybeAutoUpdate(bool gameRunning)
        {
            if (!settings.AutoUpdate || newer == null || updating || gameRunning || session.Active) return;
            if (autoTried == newer.Version) return;   // once per version (it failed, or setup was closed)
            autoTried = newer.Version;
            StartUpdate(true);
        }

        async void StartUpdate(bool auto)
        {
            var r = newer;
            if (r == null || updating) return;
            if (GamePaths.GameRunning())
            {
                AddLog("Close Half-Life: Alyx first, then press Update.", Theme.Bad);
                return;
            }
            if (session.Active && !auto && !ConfirmForm.Ask(this, "Update now?",
                    "Updating restarts the launcher, which ends your session.", "YES, UPDATE"))
                return;
            updating = true;
            updateButton.Enabled = false;
            updateLabel.Text = $"DOWNLOADING v{r.Version}...";
            AddLog($"Downloading AlyxMP v{r.Version}...", Theme.Muted);
            try
            {
                var setup = await Updater.Download(r, pct => Ui(() =>
                {
                    if (updating) updateLabel.Text = $"DOWNLOADING v{r.Version}   {pct}%";
                }));
                AddLog("Installing the update. The launcher opens again when it's done.", Theme.Good);
                Updater.StartSetup(setup, hla);
                Close();
            }
            catch (Exception e)
            {
                updating = false;
                AddLog("Couldn't update: " + e.Message, Theme.Bad);
                updateLabel.Text = "UPDATE FAILED - TRY AGAIN";
                updateButton.Enabled = true;
            }
        }

        // ------------------------------------------------------------------ status

        const int GameWaitSeconds = 60;

        /// <summary>The Game box while the game runs: green only when the mod in it works too.</summary>
        static (string Text, string Detail, Color Color) GameState(bool linked, bool ready, string modVersion, string map, double waited)
        {
            bool late = waited >= GameWaitSeconds;
            if (!linked)
                return late ? ("Game not linked", "Close it, launch it from here", Theme.Bad)
                    : ("Game is starting", "Waiting for the game...", Theme.Text);
            if (!ready)
                return late ? ("AlyxMP not loaded", "Run AlyxMP-Setup again", Theme.Bad)
                    : ("Game is running", "Waiting for AlyxMP...", Theme.Text);
            if (modVersion != ModFiles.Version)
                return ("Wrong AlyxMP version", "Run AlyxMP-Setup again", Theme.Bad);
            return ("Game is running", map == null || map == "startup" ? "Main menu" : map, Theme.Good);
        }

        void RefreshState()
        {
            bool running = GamePaths.GameRunning();
            bool linked = running && game.Connected, ready = linked && game.ModReady;
            // (waiting: for the game to answer, then for the mod in it)
            if (!running || ready || linked != wasLinked) waitingSince = DateTime.UtcNow;
            wasLinked = linked;
            var state = GameState(linked, ready, game.ModVersion, game.Map, (DateTime.UtcNow - waitingSince).TotalSeconds);
            SetStatus(runningLabel, state.Text, state.Color);
            SetStatus(runningDetail, state.Detail, Theme.Muted);

            SetStatus(sessionStatus, session.Status, session.Active ? Theme.Good : session.Problem != null ? Theme.Bad : Theme.Muted);

            launchButton.Visible = !running;
            runningLabel.Visible = runningDetail.Visible = running;

            if (nextUpdateCheck != default(DateTime) && DateTime.UtcNow > nextUpdateCheck) CheckForUpdates(null);
            MaybeAutoUpdate(running);

            var rows = session.Players;
            if (playerList.Items.Count != rows.Count || rows.Where((p, i) => !SameRow(playerList.Items[i], p)).Any())
            {
                playerList.BeginUpdate();
                playerList.Items.Clear();
                var keep = selectedId;
                foreach (var p in rows)
                {
                    var name = p.Name + (p.IsYou && p.IsHost ? " (you, host)" : p.IsYou ? " (you)" : p.IsHost ? " (host)" : "");
                    var item = new ListViewItem(new[] { name, p.Map ?? "-", p.Ping >= 0 ? p.Ping + " ms" : "" }) { Tag = p };
                    playerList.Items.Add(item);
                    if (p.Id == keep) item.Selected = true;
                }
                selectedId = rows.Any(p => p.Id == keep) ? keep : 0;
                playerList.EndUpdate();
            }
            RefreshButtons();
            RefreshLan();
        }

        /// <summary>The other player a button means: the one picked in the list, or the only one there is.</summary>
        PlayerView Target()
        {
            var others = session.Players.Where(p => !p.IsYou).ToList();
            return others.FirstOrDefault(p => p.Id == selectedId) ?? (others.Count == 1 ? others[0] : null);
        }

        int Others => session.Players.Count(p => !p.IsYou);

        /// <summary>What's on the left: name, host and join, or in a session this player's own buttons.</summary>
        void RefreshButtons()
        {
            bool active = session.Active, host = active && session.IsHost;
            int others = active ? Others : 0;
            var target = active ? Target() : null;
            nameSection.Visible = hostSection.Visible = joinSection.Visible = resetLink.Visible = !active;
            playSection.Visible = active;
            var tall = Theme.Px(host ? 304 : 168);      // (four buttons, or two)
            if (playSection.Height != tall) { playSection.Height = tall; playSection.Invalidate(); }
            shareSection.Visible = host;
            bringButton.Visible = sendWorldButton.Visible = checkpointButton.Visible = host;
            reloadButton.Visible = active && !host;
            markButton.Visible = active;
            var logHeight = Theme.Px(active ? 156 : 208);
            if (logBox.Height != logHeight)
            {
                logBox.Height = logHeight;
                logBox.SelectionStart = logBox.TextLength;
                logBox.ScrollToCaret();
            }
            leaveButton.Visible = active;
            leaveButton.Text = host ? "STOP HOSTING" : "LEAVE";
            launchButton.Text = active ? "LAUNCH GAME" : LaunchText;
            launchButton.Width = Theme.Px(active ? 186 : 382);

            goToButton.Enabled = target != null;
            goToButton.Text = others > 1 && target == null ? "GO TO... (PICK A PLAYER)" : "GO TO THEM";
            bringButton.Enabled = others > 0;
            bringButton.Text = others > 1 && target == null ? "BRING EVERYONE HERE" : "BRING HERE";
            sendWorldButton.Enabled = others > 0;
            sendWorldButton.Text = others > 1 ? "SEND MY WORLD TO EVERYONE" : "SEND MY WORLD TO GUEST";
            reloadButton.Enabled = others > 0;
        }

        void ConfirmCheckpoint()
        {
            if (ConfirmForm.Ask(this, "Restart from your last checkpoint?", "It takes everyone back. Progress since then is lost.",
                    "YES, RESTART")) session.Checkpoint();
        }

        void ConfirmSendWorld()
        {
            if (ConfirmForm.Ask(this, "Send your world?", "The other player's game loads your world as it is now, which " +
                    "interrupts them for a moment.", "YES, SEND IT") && session.IsHost) session.Resync();
        }

        /// <summary>Asks before ending a session others are in. Alone (or still connecting) there's nothing to lose.</summary>
        bool ConfirmLeave()
        {
            if (!session.Active || Others == 0) return true;
            if (!session.IsHost)
                return ConfirmForm.Ask(this, "Leave the game?", "You'll load the host's world again if you rejoin.", "YES, LEAVE");
            var names = string.Join(", ", session.Players.Where(p => !p.IsYou).Select(p => p.Name));
            return ConfirmForm.Ask(this, "Stop hosting?", names + " will be disconnected.", "YES, STOP");
        }

        static bool SameRow(ListViewItem item, PlayerView p) =>
            item.Tag is PlayerView old && old.Id == p.Id && old.Name == p.Name && old.Map == p.Map && old.Ping == p.Ping && old.IsHost == p.IsHost;

        static void SetStatus(Label label, string text, Color color)
        {
            if (label.Text != text) label.Text = text;
            if (label.ForeColor != color) label.ForeColor = color;
        }

        void AddLog(string text, Color color)
        {
            var line = DateTime.Now.ToString("HH:mm:ss  ") + text;
            Theme.AppendLine(logBox, line, color);
            PlayLogs.Write(text);
        }

        void Ui(Action a)
        {
            if (IsDisposed || !IsHandleCreated) return;
            try { BeginInvoke(a); } catch (Exception) { }
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            // (an update closes it too, and has asked already; Windows shutting down doesn't wait for an answer)
            if (e.CloseReason == CloseReason.UserClosing && !updating && !ConfirmLeave())
            {
                e.Cancel = true;
                return;
            }
            SaveSettings();
            refresh.Stop();
            LeaveSession();
            try { closingPort?.Wait(3000); } catch (Exception) { }     // (the process ends with us: let the router hear it)
            session.Dispose();
            menuKeys.Dispose();
            base.OnFormClosing(e);
        }
    }
}
