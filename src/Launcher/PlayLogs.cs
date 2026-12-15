using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace AlyxMP
{
    /// <summary>
    /// The logs a play session leaves behind: the launcher's own, written to disk as it happens (a crash or a closed
    /// window loses nothing), and what Save logs does to both of them before they're sent to anyone.
    /// </summary>
    static class PlayLogs
    {
        const long MaxSize = 5 * 1024 * 1024;
        static readonly object gate = new object();
        static bool checkedSize;

        // (ALYXMP_LOG: another file, so development runs don't write into the player's)
        public static readonly string FilePath = Environment.GetEnvironmentVariable("ALYXMP_LOG") is string p && p.Length > 0 ? p
            : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "AlyxMP", "launcher.log");

        /// <summary>Adds a line to the launcher's log file (any thread). What only matters for debugging goes just here.</summary>
        public static void Write(string text)
        {
            var line = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff  ", CultureInfo.InvariantCulture) + text + Environment.NewLine;
            lock (gate)
            {
                try
                {
                    if (!checkedSize)
                    {
                        checkedSize = true;
                        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(FilePath)));
                        var f = new FileInfo(FilePath);
                        if (f.Exists && f.Length > MaxSize)
                        {
                            File.Delete(FilePath + ".old");
                            File.Move(FilePath, FilePath + ".old");
                        }
                    }
                    File.AppendAllText(FilePath, line);
                }
                catch (Exception) { }
            }
        }

        // ------------------------------------------------------------------ which build this is

        static string exeHash;

        /// <summary>
        /// Names the build that's installed: the same 8 characters on both PCs when both ran the same AlyxMP-Setup
        /// (the version number stays 0.6.2 from one build to the next). Covers this launcher and the game scripts.
        /// </summary>
        public static string BuildId(string hla)
        {
            try
            {
                exeHash ??= Hash(File.ReadAllBytes(Assembly.GetExecutingAssembly().Location));
                var sb = new StringBuilder(exeHash);
                foreach (var f in Directory.GetFiles(ModFiles.ScriptsDir(hla), "*.lua").OrderBy(Path.GetFileName, StringComparer.OrdinalIgnoreCase))
                    sb.Append(Path.GetFileName(f).ToLowerInvariant()).Append(Hash(File.ReadAllBytes(f)));
                return Hash(Encoding.UTF8.GetBytes(sb.ToString())).Substring(0, 8);
            }
            catch (Exception) { return "unknown"; }
        }

        static string Hash(byte[] data)
        {
            using (var sha = SHA256.Create())
                return string.Concat(sha.ComputeHash(data).Select(b => b.ToString("x2")));
        }

        // ------------------------------------------------------------------ Save logs

        static readonly TimeSpan SessionGap = TimeSpan.FromHours(4);

        /// <summary>
        /// Copies the last play session out of a log that piles up across launches: everything since the last time
        /// it was silent for four hours. (Not since the last launch: that would lose the crash they relaunched after.)
        /// </summary>
        public static void CopyLastSession(string from, string to, Func<string, bool> skip)
        {
            long start = 0, n = 0;
            DateTime? last = null;
            foreach (var line in Lines(from))
            {
                if (LineTime(line) is DateTime t)
                {
                    if (last != null && t - last.Value > SessionGap) start = n;
                    last = t;
                }
                n++;
            }
            n = 0;
            using (var writer = new StreamWriter(to, false, new UTF8Encoding(false)))
                foreach (var line in Lines(from))
                    if (n++ >= start && !skip(line)) writer.WriteLine(Scrub(line));
        }

        static IEnumerable<string> Lines(string path)
        {
            // (the game keeps its log open while it runs)
            using (var src = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            using (var reader = new StreamReader(src, new UTF8Encoding(false), true))
            {
                string line;
                while ((line = reader.ReadLine()) != null) yield return line;
            }
        }

        /// <summary>The time a line starts with: the launcher's (yyyy-MM-dd HH:mm:ss) or the game's (MM/dd HH:mm:ss).</summary>
        static DateTime? LineTime(string line)
        {
            if (line.Length >= 19 && line[4] == '-' && DateTime.TryParseExact(line.Substring(0, 19), "yyyy-MM-dd HH:mm:ss",
                    CultureInfo.InvariantCulture, DateTimeStyles.None, out var t)) return t;
            if (line.Length >= 14 && line[2] == '/' && DateTime.TryParseExact(DateTime.Now.Year + "/" + line.Substring(0, 14),
                    "yyyy/MM/dd HH:mm:ss", CultureInfo.InvariantCulture, DateTimeStyles.None, out t)) return t;
            return null;
        }

        static readonly Regex Ip = new Regex(@"(?<![\d.])(?!127\.0\.0\.1(?!\d))\d{1,3}(\.\d{1,3}){3}(?![\d.]*\d)(?!\.\d)|(?<![\d.])(?!127\.0\.0\.1:)\d{1,3}(\.\d{1,3}){3}(?=:\d)");
        static readonly Regex JoinCode = new Regex(@"(?<=:\d{1,5})#\w+");
        static readonly Regex HostName = new Regex(@"(?<=(Connecting|connect) to )[^\s:]+(?=:\d)");
        static readonly string Profile = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        static readonly Regex ProfileRx = Profile.Length < 4 ? null
            : new Regex(string.Join(@"[\\/]+", Profile.Split('\\').Select(Regex.Escape)), RegexOptions.IgnoreCase);
        static readonly Regex MachineRx = Environment.MachineName.Length < 3 ? null
            : new Regex(@"\b" + Regex.Escape(Environment.MachineName) + @"\b", RegexOptions.IgnoreCase);

        /// <summary>Takes out what nobody needs to find a bug: internet addresses, join codes, the Windows user folder, the PC's name.</summary>
        public static string Scrub(string line)
        {
            line = HostName.Replace(line, "<address>");
            line = Ip.Replace(line, "<ip>");
            line = JoinCode.Replace(line, "#<code>");
            if (ProfileRx != null) line = ProfileRx.Replace(line, "<user folder>");
            if (MachineRx != null) line = MachineRx.Replace(line, "<pc>");
            return line;
        }
    }
}
