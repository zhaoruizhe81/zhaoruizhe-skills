using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio.Environment;
using ABB.Robotics.RobotStudio.Stations;
using ABB.Robotics.RobotStudio.Stations.Forms;

namespace StaticProbe
{
    public static class Probe
    {
        const string Mode = "reopened";
        static readonly string Root = Path.GetDirectoryName(typeof(Probe).Assembly.Location);
        static readonly string Candidate = Path.Combine(Root, "candidate.rspag");
        static readonly string Destination = Path.Combine(Root, "Reopened");
        static readonly string LogPath = Path.Combine(Root, "build.log");
        static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        static int pid;
        static string started, run;

        public static void AddinMain()
        {
            using (var file = new StreamWriter(File.Open(LogPath, FileMode.CreateNew)))
                file.WriteLine("Add-in loaded: " + Mode);
            UIEnvironment.Idle += OnIdle;
        }

        static void OnIdle(object sender, EventArgs args)
        {
            UIEnvironment.Idle -= OnIdle;
            var timer = new Timer { Interval = 1500 };
            timer.Tick += Run;
            timer.Start();
        }

        static Dictionary<string, object> ReadJson(string name)
        {
            return Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(Path.Combine(Root, name)));
        }

        static string CheckInputs(string expected)
        {
            var probe = ReadJson("probe.json");
            if (!Equals(probe["run"], run) || !Equals(probe["package"], expected))
                throw new InvalidOperationException("probe.json does not match launch.json");
            if (!File.Exists(Candidate)) throw new FileNotFoundException("Missing candidate.rspag");
            string hash;
            using (var stream = File.OpenRead(Candidate))
            using (var sha = SHA256.Create())
                hash = BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
            if (hash != expected) throw new InvalidOperationException("candidate.rspag SHA256 mismatch");
            return hash;
        }

        static async void Run(object sender, EventArgs args)
        {
            foreach (Form form in Application.OpenForms)
                if (form.Visible && form.Modal) return;
            var blank = Station.ActiveStation;
            if (blank == null) return;
            ((Timer)sender).Dispose();
            try
            {
                var launch = ReadJson("launch.json");
                run = launch["run"] as string;
                Guid id;
                if (!Guid.TryParseExact(run, "D", out id) || run != id.ToString("D"))
                    throw new InvalidOperationException("Invalid launch run UUID");
                using (var process = Process.GetCurrentProcess())
                {
                    pid = process.Id;
                    started = process.StartTime.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture);
                    if (!Equals(launch["pid"], pid) || !Equals(launch["started"], started) || !Equals(launch["mode"], Mode) ||
                        !System.Environment.Is64BitProcess || !System.Environment.UserInteractive || process.SessionId == 0)
                        throw new InvalidOperationException("Unexpected process or launch mode");
                }
                var expected = launch["candidateHash"] as string;
                CheckInputs(expected);
                if (blank != Station.ActiveStation || blank.GraphicComponents.Any() ||
                    blank.Irc5Controllers.Any() || blank.Connections.Count != 0)
                    throw new InvalidOperationException("Expected an empty active station");
                foreach (var name in new[] { "Output", "Reopened", "result.json", "result.json.tmp" })
                    if (File.Exists(Path.Combine(Root, name)) || Directory.Exists(Path.Combine(Root, name)))
                        throw new InvalidOperationException("Unexpected existing path: " + name);
                Log("Empty station checked, run=" + run + " pid=" + pid + " started=" + started);
                Log("Unpacking " + Candidate + " sha256=" + expected);
                var result = await StationServices.UnpackAndWorkAsync(Candidate, Destination, overwrite: false);
                if (!result.Success) throw new InvalidOperationException("Unpack & Work failed: " + result.Reason);
                var station = Station.ActiveStation;
                if (station == blank) throw new InvalidOperationException("Still in the initial station");
                Record(station, expected);
            }
            catch (Exception error)
            {
                Log("FAILED " + error);
                try { Publish(new { ok = false, mode = Mode, run, pid, started, error = error.Message }); }
                catch (IOException failure) { Log("Could not publish failure: " + failure.Message); }
            }
        }

        // PIM row vectors: transformed unit axes followed by the world origin of the part, in metres.
        static double[] Axis(Matrix4 m, Vector3 axis)
        {
            var end = (m * new Matrix4(axis)).Translation;
            var p = m.Translation;
            return new[] { end[0] - p[0], end[1] - p[1], end[2] - p[2], 0.0 };
        }

        static double[][] World(Matrix4 m)
        {
            var p = m.Translation;
            return new[] { Axis(m, new Vector3(1, 0, 0)), Axis(m, new Vector3(0, 1, 0)),
                           Axis(m, new Vector3(0, 0, 1)), new[] { p[0], p[1], p[2], 1.0 } };
        }

        static void Record(Station station, string expected)
        {
            if (station == null || station != Station.ActiveStation || station.FileInfo == null ||
                station.Irc5Controllers.Any() || station.Connections.Count != 0)
                throw new InvalidOperationException("Expected an active static station");
            var stationPath = station.FileInfo.FullName;
            if (!Directory.Exists(Destination) || !File.Exists(stationPath) ||
                !stationPath.StartsWith(Path.GetFullPath(Destination) + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase) ||
                !stationPath.EndsWith(".rsstn", StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Unexpected station file: " + stationPath);
            var parts = station.GraphicComponents.Cast<Part>().OrderBy(p => p.Name, StringComparer.Ordinal).ToArray();
            if (parts.Length == 0 || parts.Any(p => String.IsNullOrWhiteSpace(p.Name)) ||
                parts.Select(p => p.Name).Distinct(StringComparer.Ordinal).Count() != parts.Length)
                throw new InvalidOperationException("Expected a nonempty set of uniquely named parts");
            var objects = parts.Select(p => new { name = p.Name, world = World(p.Transform.GlobalMatrix) }).ToArray();
            var sha256 = CheckInputs(expected);
            Log("Recorded " + Mode + " station=" + stationPath + " parts=" + parts.Length + " sha256=" + sha256);
            Publish(new { ok = true, mode = Mode, run, pid, started, station = station.Name, stationPath,
                          package = Candidate, sha256, objects });
        }

        static void Log(string text) { File.AppendAllText(LogPath, text + System.Environment.NewLine); }

        static void Publish(object result)
        {
            var target = Path.Combine(Root, "result.json");
            var data = Encoding.UTF8.GetBytes(Json.Serialize(result));
            using (var file = File.Open(target + ".tmp", FileMode.CreateNew, FileAccess.Write, FileShare.None))
                file.Write(data, 0, data.Length);
            File.Move(target + ".tmp", target);
        }
    }
}
