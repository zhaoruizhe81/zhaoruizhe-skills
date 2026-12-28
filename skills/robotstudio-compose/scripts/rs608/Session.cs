using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;
using System.Xml;
using ABB.Robotics.RobotStudio.Stations;

namespace SprayPallet
{
    public static partial class CellBuilder
    {
#if REOPEN
        static readonly string CompiledMode = "reopened";
#else
        static readonly string CompiledMode = "first";
#endif
        static int sessionPid;
        static string sessionStarted, studioVersion, wareVersion;
        static string expectedComponent;
        static string unpackDirectory = "";
        static Station initialStation;

        static Dictionary<string,object> ReadSessionFile(string name)
        {
            return new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(
                File.ReadAllText(Path.Combine(Workspace,name)));
        }

        static void CheckInputs()
        {
            if ((Recipe.Shared && !Recipe.Dual) || Recipe.Controllers.Length != (Recipe.Dual && !Recipe.Shared ? 2 : 1))
                throw new InvalidOperationException("Controller count does not match the configured robot tasks");
            var stage = ReadSessionFile("stage.json");
            Guid run;
            if (Recipe.Mode != CompiledMode || !Guid.TryParseExact(Recipe.Run,"D",out run) || run.ToString() != Recipe.Run ||
                !Equals(stage["mode"],Recipe.Mode) || !Equals(stage["run"],Recipe.Run) ||
                !Equals(stage["plan"],Recipe.Hash) || !Equals(stage["package"],Recipe.Candidate))
                throw new InvalidOperationException("stage.json does not match the compiled recipe and mode");
            if (Hash(Path.Combine(Workspace,"plan.json")) != Recipe.Hash)
                throw new InvalidOperationException("plan.json SHA256 mismatch");
            expectedComponent = stage["component"] as string;
            var candidate = Path.Combine(Workspace,"candidate.rspag");
#if REOPEN
            if (expectedComponent == null || expectedComponent.Length != 64)
                throw new InvalidOperationException("Missing component fingerprint");
            if (!File.Exists(candidate) || Hash(candidate) != Recipe.Candidate)
                throw new InvalidOperationException("Missing or mismatched candidate.rspag");
            if (Directory.EnumerateFiles(Workspace,"CellProcess.dll",SearchOption.AllDirectories).Any() ||
                AppDomain.CurrentDomain.GetAssemblies().Any(a=>String.Equals(a.GetName().Name,"CellProcess",StringComparison.OrdinalIgnoreCase)))
                throw new InvalidOperationException("Reopen forbids local CellProcess.dll");
#else
            if (expectedComponent != "" || Recipe.Candidate.Length != 0 || File.Exists(candidate) || Directory.Exists(candidate))
                throw new InvalidOperationException("First run forbids a candidate package");
#endif
        }

        static void CheckSession(Station station)
        {
            CheckInputs();
            var launch = ReadSessionFile("launch.json");
            if (!Equals(launch["stage"],Hash(Path.Combine(Workspace,"stage.json"))))
                throw new InvalidOperationException("stage.json changed after preflight");
            using (var process = Process.GetCurrentProcess())
            {
                sessionPid = process.Id;
                sessionStarted = process.StartTime.ToUniversalTime().ToString("o",CultureInfo.InvariantCulture);
                var install = File.ReadAllText(Path.Combine(Workspace,"install.txt")).Trim();
                var exe = process.MainModule.FileName;
                if (!Equals(launch["pid"],sessionPid) || !Equals(launch["started"],sessionStarted) ||
                    !Equals(launch["run"],Recipe.Run) || !Equals(launch["mode"],Recipe.Mode) ||
                    !String.Equals(exe,Path.Combine(install,"Bin64","RobotStudio.exe"),StringComparison.OrdinalIgnoreCase) ||
                    !Environment.Is64BitProcess || !Environment.UserInteractive || process.SessionId == 0)
                    throw new InvalidOperationException("Expected a newly launched interactive RobotStudio process");
                studioVersion = FileVersionInfo.GetVersionInfo(exe).FileVersion;
                if (!studioVersion.StartsWith("6.8.") && !studioVersion.StartsWith("6.08."))
                    throw new InvalidOperationException("Unexpected RobotStudio version " + studioVersion);
            }
            if (initialStation != null || station == null || Station.ActiveStation != station ||
                station.GraphicComponents.Any() || station.Irc5Controllers.Any() || station.Connections.Count != 0)
                throw new InvalidOperationException("Expected an empty active station");
            foreach (var name in new[]{"Output","Reopened","first.json","reopened.json","first.manifest.json",
                                       "reopened.manifest.json","first.png","reopened.png"})
            {
                var path = Path.Combine(Workspace,name);
                if (File.Exists(path) || Directory.Exists(path))
                    throw new InvalidOperationException("Reused workspace: " + path);
            }
            initialStation = station;
            Log("Session mode=" + Recipe.Mode + " run=" + Recipe.Run + " pid=" + sessionPid + " started=" +
                sessionStarted + " workspace=" + Workspace + " robotstudio=" + studioVersion);
        }

        static bool Inside(string path, string root)
        {
            var prefix = Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
            return Path.GetFullPath(path).StartsWith(prefix,StringComparison.OrdinalIgnoreCase);
        }

        static string CheckStation(Station station, string root)
        {
            if (station == null || Station.ActiveStation != station || station.Name != Recipe.Name || station.FileInfo == null)
                throw new InvalidOperationException("Active station does not match " + Recipe.Name);
            var path = station.FileInfo.FullName;
            if (!Inside(path,root) || !File.Exists(path) ||
                !String.Equals(Path.GetFileName(path),Recipe.Name + ".rsstn",StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Unexpected active station path " + path + " under " + root);
            return path;
        }

        static void CheckUnpacked(Station station, string destination)
        {
            if (CompiledMode != "reopened" || initialStation == null || station == initialStation ||
                !Inside(destination,Path.Combine(Workspace,"Reopened")) || !Directory.Exists(destination))
                throw new InvalidOperationException("Expected a newly unpacked station in " + destination);
            var path = CheckStation(station,destination);
            var component = (SmartComponent)station.GraphicComponents.Single(x=>x.Name=="SprayPalletProcess");
            var asset = component.Assets.Cast<Asset>().Single(x=>x.Name=="CellProcess.dll");
            using (var data = new MemoryStream(asset.GetData(),false))
                if (Hash(data) != expectedComponent)
                    throw new InvalidOperationException("Unpacked CellProcess.dll SHA256 mismatch");
            unpackDirectory = Path.GetFullPath(destination);
            Log("Active unpacked station " + path + " component=" + expectedComponent);
        }

        static string ControllerVersion(RsIrc5Controller controller, string stationFile, string root)
        {
            var folder = Path.GetFullPath(Path.Combine(Path.GetDirectoryName(stationFile),controller.SystemPath));
            if (!Inside(folder,root))
                throw new InvalidOperationException(controller.Name + " outside session: " + folder);
            var xml = new XmlDocument { XmlResolver = null };
            var settings = new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null };
            using (var reader = XmlReader.Create(Path.Combine(folder,"system.xml"),settings)) xml.Load(reader);
            var name = xml.SelectSingleNode("/SystemProperties/SystemName");
            var versions = xml.SelectNodes("/SystemProperties/UsedMedia/Media[@name='RobotWare']/@version");
            if (name == null || name.InnerText != controller.Name || versions.Count != 1 || !versions[0].Value.StartsWith("6.08."))
                throw new InvalidOperationException("Controller or RobotWare mismatch in " + folder);
            Log(controller.Name + " system=" + folder + " robotware=" + versions[0].Value);
            return versions[0].Value;
        }

        static RsIrc5Controller CheckSharedTasks(Station station)
        {
            var controller = station.Irc5Controllers.Single();
            var pick = (Mechanism)station.GraphicComponents.Single(x=>x.Name==Recipe.Pick);
            var spray = (Mechanism)station.GraphicComponents.Single(x=>x.Name==Recipe.Spray);
            var mapping = controller.Name + " " + pick.Name + "=" + (pick.Task==null ? "missing" : pick.Task.Name) +
                " " + spray.Name + "=" + (spray.Task==null ? "missing" : spray.Task.Name);
            if (controller.Name != Recipe.Controllers[0] || controller.Tasks.Count() != 2 ||
                pick.Task == null || pick.Task.Name != "T_ROB1" || !controller.Tasks.Contains(pick.Task) ||
                spray.Task == null || spray.Task.Name != "T_ROB2" || !controller.Tasks.Contains(spray.Task))
                throw new InvalidOperationException("MultiMove expected pick=T_ROB1 spray=T_ROB2, got " + mapping);
            Log("MultiMove mapped " + mapping);
            return controller;
        }

        static void CheckPlayback(Station station, string package, string mode)
        {
            if (mode != CompiledMode || initialStation == null)
                throw new InvalidOperationException("Wrong playback mode or missing launch");
#if REOPEN
            var root = unpackDirectory;
            if (root.Length == 0 || !String.Equals(package,Path.Combine(Workspace,"candidate.rspag"),StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Missing unpack evidence");
#else
            var root = Path.Combine(Workspace,"Output");
            if (station != initialStation || !Inside(package,root))
                throw new InvalidOperationException("Unexpected first-run station or package");
#endif
            var file = CheckStation(station,root);
            var controllers = station.Irc5Controllers.ToArray();
            if (!controllers.Select(c=>c.Name).OrderBy(n=>n).SequenceEqual(Recipe.Controllers.OrderBy(n=>n)) ||
                !controllers.All(IsControllerReady))
                throw new InvalidOperationException("Unexpected or disconnected virtual controllers");
            if (Recipe.Shared) CheckSharedTasks(station);
            var versions = controllers.Select(c=>ControllerVersion(c,file,root)).Distinct().ToArray();
            if (versions.Length != 1) throw new InvalidOperationException("Inconsistent RobotWare versions");
            wareVersion = versions[0];
        }

        // Never expose a partial trace or replace evidence from a prior writer.
        static void Publish(string name, Action<Stream> write)
        {
            var target = Path.Combine(Workspace,name);
            var pending = target + ".tmp";
            using (var stream = File.Open(pending,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                write(stream);
            File.Move(pending,target);
        }

        static void PublishJson(string name, object value)
        {
            var json = new JavaScriptSerializer { MaxJsonLength=32000000 }.Serialize(value);
            var data = Encoding.UTF8.GetBytes(json);
            Publish(name,stream=>stream.Write(data,0,data.Length));
        }

        static void PublishRecord(Station station, string package, string packageHash, object trace, bool complete)
        {
            if (Hash(Path.Combine(Workspace,"plan.json")) != Recipe.Hash)
                throw new InvalidOperationException("Plan changed during playback");
            if (Hash(package) != packageHash) throw new InvalidOperationException("Package changed during playback");
            var mode = Recipe.Mode;
            PublishJson(mode + ".json",trace);
            Log((complete ? "Recorded " : "Recorded incomplete ") + mode);
            PublishJson(mode + ".manifest.json",new {
                mode, run=Recipe.Run, plan=Recipe.Hash, package=packageHash,
                trace=Hash(Path.Combine(Workspace,mode + ".json")), log=Hash(Path.Combine(Workspace,"build.log")),
                pid=sessionPid, started=sessionStarted, workspace=Workspace, destination=unpackDirectory,
                station=station.Name, robotstudio=studioVersion, robotware=wareVersion
            });
        }
    }
}
