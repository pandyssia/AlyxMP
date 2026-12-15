using System;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

namespace AlyxMP
{
    /// <summary>A game someone on the local network is hosting, as its announcement said.</summary>
    sealed class LanGame
    {
        public string Ip;             // where the announcement came from (never what it claims)
        public int Port;
        public string Code;           // the join code: shared on the local network only
        public string Host;           // the host's name
        public string Map;            // null: not in a level
        public int Players, Max;
        public bool Password;
        public bool Compatible;       // same protocol as ours
        public DateTime Seen;

        public string Address => $"{Ip}:{Port}#{Code}";
        public string Key => $"{Ip}:{Port}";

        public override string ToString()
        {
            var s = $"{Host.Replace('_', ' ')}  -  {Map ?? "main menu"}  -  {Players}/{Max} players";
            if (Password) s += "  -  password";
            if (!Compatible) s += "  -  DIFFERENT VERSION";
            return s;
        }
    }

    /// <summary>
    /// Finding games on the local network without typing an address. A host announces its game once a
    /// second by UDP broadcast on port 27421; broadcasts don't leave the local network (they don't cross
    /// routers or VPNs like Tailscale, where you still type the address). The announcement carries the
    /// join code, so the host can turn it off ("Show this game on my network").
    /// Everything received is untrusted: each field is checked, and the address used is the sender's.
    /// </summary>
    static class Lan
    {
        public const int Port = 27421;
        const string Magic = "AMPLAN1";
        static readonly Regex CodeRx = new Regex(@"^[A-Z0-9]{4,12}\z");

        // ---------------------------------------------------------------- announcing (host)

        static UdpClient sender;

        /// <summary>Announces our game once (call it about once a second while hosting).</summary>
        public static void Announce(string host, string map, int players, int max, bool password, int port, string code)
        {
            var text = string.Join("\t", Magic, Session.Proto.ToString(), Clean.Name(host), Clean.Map(map) ?? "-",
                players.ToString(), max.ToString(), password ? "1" : "0", port.ToString(), code ?? "");
            var data = Encoding.ASCII.GetBytes(text);
            try
            {
                if (sender == null) sender = new UdpClient { EnableBroadcast = true };
                foreach (var target in BroadcastAddresses())
                {
                    try { sender.Send(data, data.Length, new IPEndPoint(target, Port)); }
                    catch (SocketException) { }
                }
            }
            catch (Exception)
            {
                try { sender?.Close(); } catch (Exception) { }
                sender = null;
            }
        }

        /// <summary>
        /// Every network we're on (each adapter's own broadcast address, so a PC with a VPN or virtual
        /// adapters still announces on the real network), plus the general one and this PC itself.
        /// </summary>
        static IEnumerable<IPAddress> BroadcastAddresses()
        {
            var list = new List<IPAddress> { IPAddress.Broadcast, IPAddress.Loopback };
            try
            {
                foreach (var ni in NetworkInterface.GetAllNetworkInterfaces())
                {
                    if (ni.OperationalStatus != OperationalStatus.Up || ni.NetworkInterfaceType == NetworkInterfaceType.Loopback) continue;
                    foreach (var ua in ni.GetIPProperties().UnicastAddresses)
                    {
                        if (ua.Address.AddressFamily != AddressFamily.InterNetwork || ua.IPv4Mask == null) continue;
                        var ip = ua.Address.GetAddressBytes();
                        var mask = ua.IPv4Mask.GetAddressBytes();
                        if (mask.All(b => b == 0)) continue;
                        var bc = new byte[4];
                        for (int i = 0; i < 4; i++) bc[i] = (byte)(ip[i] | ~mask[i]);
                        var a = new IPAddress(bc);
                        if (!list.Contains(a)) list.Add(a);
                    }
                }
            }
            catch (Exception) { }
            return list;
        }

        // ---------------------------------------------------------------- listening (everyone)

        static readonly object gate = new object();
        static readonly Dictionary<string, LanGame> games = new Dictionary<string, LanGame>();
        static Thread listenThread;

        /// <summary>Starts listening for announcements (once; it keeps going while the launcher runs).</summary>
        public static void Listen(Action<string> log)
        {
            if (listenThread != null) return;
            listenThread = new Thread(() =>
            {
                UdpClient udp;
                try
                {
                    udp = new UdpClient { ExclusiveAddressUse = false };
                    udp.Client.SetSocketOption(SocketOptionLevel.Socket, SocketOptionName.ReuseAddress, true);
                    udp.Client.Bind(new IPEndPoint(IPAddress.Any, Port));
                }
                catch (Exception e)
                {
                    log?.Invoke($"Can't look for games on your network ({e.Message}). Type the host's address instead.");
                    return;
                }
                while (true)
                {
                    try
                    {
                        var from = new IPEndPoint(IPAddress.Any, 0);
                        var data = udp.Receive(ref from);
                        var g = Parse(data, from.Address);
                        if (g != null) lock (gate) games[g.Key] = g;
                    }
                    catch (SocketException) { }
                    catch (ObjectDisposedException) { return; }
                }
            }) { IsBackground = true, Name = "lan" };
            listenThread.Start();
        }

        static LanGame Parse(byte[] data, IPAddress from)
        {
            if (data.Length > 300 || from.AddressFamily != AddressFamily.InterNetwork) return null;
            var f = Encoding.ASCII.GetString(data).Split('\t');
            if (f.Length != 9 || f[0] != Magic) return null;
            if (!int.TryParse(f[1], out var proto) || !int.TryParse(f[4], out var players) || !int.TryParse(f[5], out var max)
                || !int.TryParse(f[7], out var port)) return null;
            if (port < 1 || port > 65535 || players < 0 || players > 64 || max < 1 || max > 64) return null;
            var code = f[8].Trim().ToUpperInvariant();
            if (!CodeRx.IsMatch(code)) return null;
            // (a game hosted on this PC announces itself as 127.0.0.1 and on the LAN: keep one)
            var ip = from.ToString();
            return new LanGame
            {
                Ip = ip, Port = port, Code = code, Host = Clean.Name(f[2]), Map = f[3] == "-" ? null : Clean.Map(f[3]),
                Players = players, Max = max, Password = f[6] == "1", Compatible = proto == Session.Proto, Seen = DateTime.UtcNow,
            };
        }

        /// <summary>The games heard from in the last few seconds, one per host.</summary>
        public static List<LanGame> Games()
        {
            var now = DateTime.UtcNow;
            lock (gate)
            {
                foreach (var k in games.Where(kv => (now - kv.Value.Seen).TotalSeconds > 4).Select(kv => kv.Key).ToList()) games.Remove(k);
                // A host with several network adapters is heard once from each (and a host on this PC on
                // loopback too): one game is one port + join code. List the address we can best reach: one on
                // a network we're on, not a self-assigned 169.254 or loopback one.
                var subnets = LocalSubnets();
                return games.Values
                    .GroupBy(g => g.Port + "#" + g.Code)
                    .Select(grp => grp.OrderByDescending(g => Reach(g.Ip, subnets)).ThenByDescending(g => g.Seen).First())
                    .OrderBy(g => g.Host, StringComparer.OrdinalIgnoreCase).ThenBy(g => g.Key).ToList();
            }
        }

        static int Reach(string ip, List<byte[][]> subnets)
        {
            if (!IPAddress.TryParse(ip, out var a)) return 0;
            var b = a.GetAddressBytes();
            if (b[0] == 127) return 0;
            int score = b[0] == 169 && b[1] == 254 ? 1 : 2;
            foreach (var s in subnets)
            {
                bool same = true;
                for (int i = 0; i < 4; i++) if ((b[i] & s[1][i]) != (s[0][i] & s[1][i])) same = false;
                if (same) return score + 2;
            }
            return score;
        }

        /// <summary>Our IPv4 addresses with their masks (not self-assigned ones).</summary>
        static List<byte[][]> LocalSubnets()
        {
            var list = new List<byte[][]>();
            try
            {
                foreach (var ni in NetworkInterface.GetAllNetworkInterfaces())
                {
                    if (ni.OperationalStatus != OperationalStatus.Up || ni.NetworkInterfaceType == NetworkInterfaceType.Loopback) continue;
                    foreach (var ua in ni.GetIPProperties().UnicastAddresses)
                    {
                        if (ua.Address.AddressFamily != AddressFamily.InterNetwork || ua.IPv4Mask == null) continue;
                        var ip = ua.Address.GetAddressBytes();
                        if (ip[0] == 169 && ip[1] == 254) continue;
                        list.Add(new[] { ip, ua.IPv4Mask.GetAddressBytes() });
                    }
                }
            }
            catch (Exception) { }
            return list;
        }
    }
}
