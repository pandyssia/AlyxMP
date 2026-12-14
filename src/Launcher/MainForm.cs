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
        readonly Button copyButton = Theme.Button("Copy");
        readonly LinkLabel publicIpLink = new LinkLabel { Text = "show my public IP", AutoSize = true };
        readonly TextBox joinBox = Theme.TextBox();
        readonly TextBox joinPwBox = Theme.TextBox();
        readonly Button joinButton = Theme.Button("JOIN", true);
        readonly Button launchButton = Theme.Button("LAUNCH HALF-LIFE: ALYX", true);
        readonly Button resyncButton = Theme.Button("RESYNC MY WORLD");
        readonly Button leaveButton = Theme.Button("LEAVE SESSION");
        readonly ListView playerList = new ListView();
        // what the /tp, /stuck and /checkpoint chat commands do, for players in a headset
        readonly Button goToButton = Theme.Button("GO TO THEM");
        readonly Button bringButton = Theme.Button("BRING HERE");
        readonly Button stuckButton = Theme.Button("I'M STUCK");
        readonly Button saveButton = Theme.Button("SAVE NOW");
        readonly Button bringAllButton = Theme.Button("BRING EVERYONE HERE");
        readonly Button checkpointButton = Theme.Button("RESTART CHECKPOINT");
        readonly Button lanModeButton = Theme.Button("LAN: Auto");
        readonly CheckBox debugCheck = Theme.Check("Debug log");
        readonly Button saveLogsButton = Theme.Button("SAVE LOGS");
        bool savingLogs;
        readonly ToolTip tips = new ToolTip();
        int selectedId;               // the player picked in the list (the list is rebuilt as pings change)
        readonly RichTextBox chatBox = Theme.LogBox();
        readonly TextBox chatInput = Theme.TextBox();
        readonly Button chatSend = Theme.Button("Send");
        readonly RichTextBox logBox = Theme.LogBox();
        readonly Label gameStatus = Theme.Label("", Theme.UiBold);
        readonly Label modStatus = Theme.Label("", Theme.UiBold);
        readonly Label sessionStatus = Theme.Label("", Theme.UiBold);
        readonly Timer refresh = new Timer { Interval = 500 };
        readonly Panel updateBanner = new Panel { Visible = false };
        readonly Label updateLabel = Theme.Label("", Theme.UiBold, Theme.Accent);
        readonly Button updateButton = Theme.Button("UPDATE", true);
        readonly LinkLabel updatesLink = new LinkLabel { Text = "update log", AutoSize = true };

        readonly StartupAction startup;
        readonly ChatOverlay chatOverlay;
        readonly MenuKeys menuKeys;
        int mappedPort;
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
            HlaUi.Init(hla);

            Text = "Alyx Multiplayer";
            Theme.Apply(this);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }

            BuildLayout();
            Theme.ScaleLayout(this, new Size(900, 716));
            foreach (ColumnHeader col in playerList.Columns) col.Width = Theme.Px(col.Width);
            LoadSettings();

            game.Log += msg => Ui(() => AddLog(msg, Theme.Muted));
            session.Log += msg => Ui(() => AddLog(msg, Theme.Text));
            session.Chat += (name, text) => Ui(() => Theme.AppendLine(chatBox, $"{name}: {text}", Theme.Text));
            session.Changed += () => Ui(RefreshState);
            Lan.Listen(msg => Ui(() => AddLog(msg, Theme.Muted)));
            refresh.Tick += (s, e) => RefreshState();
            refresh.Start();
            chatOverlay = new ChatOverlay(text => session.SendChat(text), () => session.Active);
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

            AddLog($"Alyx MP {ModFiles.Label} - Half-Life: Alyx at {hla}", Theme.Muted);
            if (!ModFiles.ModInstalled(hla))
                AddLog("The mod's game files are missing. Run AlyxMP-Setup.exe again.", Theme.Bad);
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
                ToggleHost();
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
            var version = Theme.Label("v" + ModFiles.Label, Theme.Ui, Theme.Muted);
            version.Location = new Point(400, 32);
            updatesLink.Location = new Point(version.Left + version.PreferredWidth + 6, 32);
            StyleLink(updatesLink);
            updatesLink.LinkClicked += (s, e) => ShowUpdates();
            Controls.Add(updatesLink);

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
            gameStatus.Location = new Point(22, 58);
            modStatus.Location = new Point(300, 58);
            sessionStatus.Location = new Point(520, 58);
            Controls.AddRange(new Control[] { title, version, gameStatus, modStatus, sessionStatus });

            var nameLabel = Theme.Label("YOUR NAME", Theme.Header, Theme.Accent);
            nameLabel.Location = new Point(20, 92);
            nameBox.SetBounds(110, 89, 200, 22);
            nameBox.MaxLength = 20;
            Controls.AddRange(new Control[] { nameLabel, nameBox });

            // host
            var host = Theme.Section("Host a game", new Rectangle(20, 122, 410, 186));
            var portLabel = Theme.Label("Port");
            portLabel.Location = new Point(14, 34);
            portBox.SetBounds(50, 31, 64, 22);
            var pwLabel = Theme.Label("Password (optional)");
            pwLabel.Location = new Point(130, 34);
            hostPwBox.SetBounds(250, 31, 146, 22);
            upnpCheck.Location = new Point(14, 62);
            lanCheck.Location = new Point(236, 62);
            tips.SetToolTip(upnpCheck, "Asks your router to open the port, so friends can join over the internet.");
            tips.SetToolTip(lanCheck, "Lists your game for other launchers on your home network, so they can join without " +
                "typing the address. Anyone on your network can see the join code.");
            hostButton.SetBounds(14, 88, 382, 34);
            hostButton.Click += (s, e) => ToggleHost();
            shareLabel.Location = new Point(14, 132);
            copyButton.SetBounds(330, 152, 66, 24);
            copyButton.Visible = false;
            copyButton.Click += (s, e) => { if (shareAddress != null) Clipboard.SetText(shareAddress); };
            publicIpLink.Location = new Point(14, 157);
            StyleLink(publicIpLink);
            publicIpLink.Visible = false;
            publicIpLink.LinkClicked += (s, e) => ShowPublicIp();
            host.Controls.AddRange(new Control[] { portLabel, portBox, pwLabel, hostPwBox, upnpCheck, lanCheck, hostButton, shareLabel, copyButton, publicIpLink });
            Controls.Add(host);

            // join
            var join = Theme.Section("Join a game", new Rectangle(20, 316, 410, 192));
            lanHint.Location = new Point(14, 28);
            lanList.SetBounds(14, 46, 382, 74);
            lanList.BorderStyle = BorderStyle.None;
            lanList.BackColor = Theme.Field;
            lanList.ForeColor = Theme.Text;
            lanList.Font = Theme.Ui;
            lanList.IntegralHeight = false;
            lanList.SelectedIndexChanged += (s, e) =>
            {
                if (lanList.SelectedItem is LanGame g) joinBox.Text = g.Address;
            };
            lanList.DoubleClick += (s, e) => { if (lanList.SelectedItem is LanGame g) JoinLan(g); };
            var addrLabel = Theme.Label("Address");
            addrLabel.Location = new Point(14, 131);
            joinBox.SetBounds(80, 128, 316, 22);
            var jpwLabel = Theme.Label("Password");
            jpwLabel.Location = new Point(14, 163);
            joinPwBox.SetBounds(80, 160, 150, 22);
            joinButton.SetBounds(246, 155, 150, 30);
            joinButton.Click += (s, e) => DoJoin();
            joinBox.KeyDown += (s, e) => { if (e.KeyCode == Keys.Enter) { e.SuppressKeyPress = true; DoJoin(); } };
            join.Controls.AddRange(new Control[] { lanHint, lanList, addrLabel, joinBox, jpwLabel, joinPwBox, joinButton });
            Controls.Add(join);

            // game
            var gameBox = Theme.Section("Game", new Rectangle(20, 516, 410, 184));
            launchButton.SetBounds(14, 32, 382, 38);
            launchButton.Click += (s, e) => LaunchGame();
            resyncButton.SetBounds(14, 78, 186, 30);
            resyncButton.Click += (s, e) => session.Resync();
            leaveButton.SetBounds(210, 78, 186, 30);
            leaveButton.Click += (s, e) => LeaveSession();
            tips.SetToolTip(resyncButton, "Loads the host's latest save if your world got out of step (the host: sends it to everyone).");
            bringAllButton.SetBounds(14, 114, 186, 26);
            bringAllButton.Click += (s, e) => session.BringAll();
            tips.SetToolTip(bringAllButton, "Host: teleports everyone in your level next to you.");
            checkpointButton.SetBounds(210, 114, 186, 26);
            checkpointButton.Click += (s, e) => ConfirmCheckpoint();
            tips.SetToolTip(checkpointButton, "Host: everyone back to your last checkpoint (autosave).");
            lanModeButton.SetBounds(14, 148, 104, 26);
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
            debugCheck.Location = new Point(128, 152);
            debugCheck.AutoSize = true;
            tips.SetToolTip(debugCheck, "Records everything the mod syncs in the game's console log, for bug reports. " +
                "Takes effect the next time you launch.");
            saveLogsButton.SetBounds(250, 148, 146, 26);
            saveLogsButton.Click += (s, e) => SaveLogs();
            tips.SetToolTip(saveLogsButton, "Copies the game's console log and this launcher's log into a folder on your " +
                "desktop, ready to send.");
            gameBox.Controls.AddRange(new Control[] { launchButton, resyncButton, leaveButton, bringAllButton, checkpointButton,
                lanModeButton, debugCheck, saveLogsButton });
            Controls.Add(gameBox);

            // players
            var playersBox = Theme.Section("Players", new Rectangle(450, 92, 430, 170));
            playerList.SetBounds(10, 26, 410, 98);
            playerList.MultiSelect = false;
            playerList.HideSelection = false;
            playerList.SelectedIndexChanged += (s, e) =>
            {
                if (playerList.SelectedItems.Count > 0 && playerList.SelectedItems[0].Tag is PlayerView sel) selectedId = sel.Id;
                RefreshButtons();
            };
            goToButton.SetBounds(10, 130, 98, 30);
            goToButton.Click += (s, e) => { if (selectedId != 0) session.GoTo(selectedId); };
            tips.SetToolTip(goToButton, "Teleports you next to the player picked in the list.");
            bringButton.SetBounds(114, 130, 98, 30);
            bringButton.Click += (s, e) => { if (selectedId != 0) session.Bring(selectedId); };
            tips.SetToolTip(bringButton, "Host: teleports the player picked in the list next to you.");
            stuckButton.SetBounds(218, 130, 98, 30);
            stuckButton.Click += (s, e) => session.Stuck();
            tips.SetToolTip(stuckButton, "Reloads you into the host's world, next to them.");
            saveButton.SetBounds(322, 130, 98, 30);
            saveButton.Click += (s, e) => session.SaveGame();
            tips.SetToolTip(saveButton, "The host saves now (a guest asks the host to).");
            playersBox.Controls.AddRange(new Control[] { goToButton, bringButton, stuckButton, saveButton });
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

            // chat
            var chat = Theme.Section("Chat", new Rectangle(450, 272, 430, 168));
            chatBox.SetBounds(10, 26, 410, 100);
            chatInput.SetBounds(10, 134, 330, 22);
            chatInput.MaxLength = 120;
            chatSend.SetBounds(346, 132, 74, 26);
            chatSend.Click += (s, e) => SendChat();
            chatInput.KeyDown += (s, e) => { if (e.KeyCode == Keys.Enter) { e.SuppressKeyPress = true; SendChat(); } };
            chat.Controls.AddRange(new Control[] { chatBox, chatInput, chatSend });
            Controls.Add(chat);

            // log
            var log = Theme.Section("Log", new Rectangle(450, 450, 430, 250));
            logBox.SetBounds(10, 26, 410, 214);
            log.Controls.Add(logBox);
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

        void ShowLanMode()
        {
            lanModeButton.Text = settings.LanMode == "on" ? "LAN: On" : settings.LanMode == "off" ? "LAN: Off" : "LAN: Auto";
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

        void ToggleHost()
        {
            if (session.Active)
            {
                LeaveSession();
                return;
            }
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
                Task.Run(() =>
                {
                    var ip = Upnp.Open(port, out var error);
                    Ui(() =>
                    {
                        if (ip != null && ip != "?")
                        {
                            mappedPort = port;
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
                AddLog($"{g.Host.Replace('_', ' ')} is running a different version of Alyx MP - you both need the same one.", Theme.Bad);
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
                var keep = (lanList.SelectedItem as LanGame)?.Key;
                lanList.BeginUpdate();
                lanList.Items.Clear();
                foreach (var g in games)
                {
                    lanList.Items.Add(g);
                    if (g.Key == keep) lanList.SelectedItem = g;
                }
                lanList.EndUpdate();
            }
            lanHint.Text = session.Active ? "" : games.Count == 0
                ? "Looking for games on your network..."
                : "Games on your network - double-click to join:";
        }

        void LeaveSession()
        {
            session.Stop();
            if (mappedPort != 0)
            {
                var p = mappedPort;
                mappedPort = 0;
                Task.Run(() => Upnp.Close(p));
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
                    AddLog("Half-Life: Alyx is already running but wasn't started from here, so the mod can't talk to it. Close the game and press Launch.", Theme.Bad);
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
        /// </summary>
        void SaveLogs()
        {
            if (savingLogs) return;
            savingLogs = true;
            saveLogsButton.Enabled = false;
            var launcherLog = logBox.Text;
            var role = !session.Active ? "offline" : session.IsHost ? "host" : "guest";
            var who = new string((nameBox.Text.Trim().Length > 0 ? nameBox.Text.Trim() : "player")
                .Where(c => char.IsLetterOrDigit(c) || c == '-' || c == '_').Take(24).ToArray());
            var folder = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
                "AlyxMP logs", $"{DateTime.Now:yyyy-MM-dd_HHmm}_{role}_{(who.Length > 0 ? who : "player")}");
            Task.Run(() =>
            {
                System.IO.Directory.CreateDirectory(folder);
                System.IO.File.WriteAllText(System.IO.Path.Combine(folder, "launcher.log"), launcherLog);
                var console = FindConsoleLog(hla);
                if (console == null) return (string)null;
                // the game keeps the file open while it runs; lines the game repeats every frame are left out
                using (var src = new System.IO.FileStream(console, System.IO.FileMode.Open, System.IO.FileAccess.Read,
                    System.IO.FileShare.ReadWrite | System.IO.FileShare.Delete))
                using (var reader = new System.IO.StreamReader(src, new System.Text.UTF8Encoding(false), true))
                using (var writer = new System.IO.StreamWriter(System.IO.Path.Combine(folder, "console.log"), false,
                    new System.Text.UTF8Encoding(false)))
                {
                    string line;
                    while ((line = reader.ReadLine()) != null)
                        if (!NoisyConsoleLine(line)) writer.WriteLine(line);
                }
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

        void SendChat()
        {
            var text = chatInput.Text.Trim();
            if (text.Length == 0) return;
            if (!session.Active)
            {
                AddLog("Host or join a game to chat.", Theme.Muted);
                return;
            }
            session.SendChat(text);
            chatInput.Clear();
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
                            AddLog($"Alyx MP v{found.Version} is out." + (settings.AutoUpdate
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
            if (newer == null || updating) return;
            updateLabel.Text = "UPDATE AVAILABLE: v" + newer.Version;
            updateButton.Enabled = true;
        }

        void ShowUpdates()
        {
            if (releases.Count == 0 && !checking)
            {
                // nothing fetched yet (offline at startup?): try now, then show it
                updatesLink.Enabled = false;
                CheckForUpdates(() =>
                {
                    updatesLink.Enabled = true;
                    ShowUpdates();
                });
                return;
            }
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
            if (session.Active && !auto && MessageBox.Show(this,
                    "Updating restarts the launcher, which ends your session. Update now?", "Alyx Multiplayer",
                    MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
                return;
            updating = true;
            updateButton.Enabled = false;
            updateLabel.Text = $"DOWNLOADING v{r.Version}...";
            AddLog($"Downloading Alyx MP v{r.Version}...", Theme.Muted);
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

        void RefreshState()
        {
            bool running = GamePaths.GameRunning();
            if (!running) SetStatus(gameStatus, "Game: not running", Theme.Muted);
            else if (!game.Connected) SetStatus(gameStatus, "Game: running (not linked)", Theme.Bad);
            else if (game.Map == null || game.Map == "startup") SetStatus(gameStatus, "Game: main menu", Theme.Text);
            else SetStatus(gameStatus, "Game: " + game.Map, Theme.Good);

            if (!game.Connected) SetStatus(modStatus, "Mod: -", Theme.Muted);
            else if (game.ModReady) SetStatus(modStatus, "Mod: loaded " + (game.ModVersion == ModFiles.Version ? ModFiles.Label : game.ModVersion), Theme.Good);
            else SetStatus(modStatus, "Mod: loading...", Theme.Text);

            SetStatus(sessionStatus, session.Status, session.Active ? Theme.Good : Theme.Muted);

            hostButton.Text = session.Active && session.IsHost ? "STOP HOSTING" : "START HOSTING";
            hostButton.Enabled = !session.Active || session.IsHost;
            joinButton.Enabled = !session.Active;
            leaveButton.Enabled = session.Active;
            resyncButton.Enabled = session.Active;
            resyncButton.Text = session.IsHost ? "SEND MY WORLD TO ALL" : "RESYNC MY WORLD";
            launchButton.Enabled = !running;
            launchButton.Text = running ? "GAME IS RUNNING" : "LAUNCH HALF-LIFE: ALYX";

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

        /// <summary>Which of the teleport / save buttons make sense right now.</summary>
        void RefreshButtons()
        {
            var sel = session.Players.FirstOrDefault(p => p.Id == selectedId);
            bool other = session.Active && sel != null && !sel.IsYou;
            goToButton.Enabled = other;
            bringButton.Enabled = other && session.IsHost;
            stuckButton.Enabled = session.Active && !session.IsHost;
            saveButton.Enabled = session.Active;
            bringAllButton.Enabled = session.Active && session.IsHost && session.Players.Count > 1;
            checkpointButton.Enabled = session.Active && session.IsHost;
        }

        void ConfirmCheckpoint()
        {
            var answer = MessageBox.Show(this, "Restart everyone from your last checkpoint? Progress since then is lost.",
                "Restart from checkpoint", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2);
            if (answer == DialogResult.Yes) session.Checkpoint();
        }

        static bool SameRow(ListViewItem item, PlayerView p) =>
            item.Tag is PlayerView old && old.Id == p.Id && old.Name == p.Name && old.Map == p.Map && old.Ping == p.Ping && old.IsHost == p.IsHost;

        static void SetStatus(Label label, string text, Color color)
        {
            if (label.Text != text) label.Text = text;
            if (label.ForeColor != color) label.ForeColor = color;
        }

        // (development: set ALYXMP_LOG to a file path and the log is written there too)
        static readonly string DevLog = Environment.GetEnvironmentVariable("ALYXMP_LOG");

        void AddLog(string text, Color color)
        {
            var line = DateTime.Now.ToString("HH:mm:ss  ") + text;
            Theme.AppendLine(logBox, line, color);
            if (string.IsNullOrEmpty(DevLog)) return;
            try { System.IO.File.AppendAllText(DevLog, line + Environment.NewLine); } catch (Exception) { }
        }

        void Ui(Action a)
        {
            if (IsDisposed || !IsHandleCreated) return;
            try { BeginInvoke(a); } catch (Exception) { }
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            SaveSettings();
            refresh.Stop();
            LeaveSession();
            session.Dispose();
            chatOverlay.Dispose();
            menuKeys.Dispose();
            base.OnFormClosing(e);
        }
    }
}
