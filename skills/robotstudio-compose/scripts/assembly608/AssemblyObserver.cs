using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio.Environment;
using ABB.Robotics.RobotStudio.Stations;

namespace RSQ
{
    public static partial class AssemblyObserver
    {
#if REOPEN
        const string Mode = "reopened";
#else
        const string Mode = "first";
#endif
        static readonly string Workspace = Path.GetDirectoryName(typeof(AssemblyObserver).Assembly.Location);
        static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        static string run, started, stageHash, destination = "";
        static int pid;
        static Dictionary<string, string> stage;

        static string Local(string name) { return Path.Combine(Workspace, name); }
        static void Log(string line) { File.AppendAllText(Local("build.log"), line + "\r\n"); }
        static string Hash(Stream stream)
        {
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
        }
        static string Hash(byte[] bytes) { using (var stream = new MemoryStream(bytes, false)) return Hash(stream); }
        static string Hash(string path) { using (var stream = File.OpenRead(path)) return Hash(stream); }

        static void Publish(string file, object value)
        {
            var bytes = Encoding.UTF8.GetBytes(Json.Serialize(value));
            var pending = Local(file + ".tmp");
            using (var stream = File.Open(pending, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                stream.Write(bytes, 0, bytes.Length);
            File.Move(pending, Local(file));
        }

        public static void AddinMain()
        {
            using (var file = new StreamWriter(File.Open(Local("build.log"), FileMode.CreateNew)))
                file.WriteLine("Assembly observer loaded: " + Mode);
            UIEnvironment.Idle += OnIdle;
        }

        static void OnIdle(object sender, EventArgs args)
        {
            UIEnvironment.Idle -= OnIdle;
            Log("Waiting for the empty station and startup dialogs");
            var timer = new Timer { Interval = 1500 };
            timer.Tick += Run;
            timer.Start();
        }

        static void CheckLaunch(Station blank)
        {
            stageHash = Hash(Local("stage.json"));
            stage = Json.Deserialize<Dictionary<string, string>>(File.ReadAllText(Local("stage.json")));
            var launch = Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(Local("launch.json")));
            run = stage["run"];
            Guid id;
            using (var process = Process.GetCurrentProcess())
            {
                pid = process.Id;
                started = process.StartTime.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture);
                if (!Guid.TryParseExact(run, "D", out id) || run != id.ToString("D") || stage["mode"] != Mode ||
                    !Equals(launch["stage"], stageHash) || !Equals(launch["pid"], pid) || !Equals(launch["started"], started) ||
                    !Equals(launch["mode"], Mode) || !Equals(launch["run"], run) ||
                    !String.Equals(process.MainModule.FileName, launch["exe"] as string, StringComparison.OrdinalIgnoreCase) ||
                    !System.Environment.Is64BitProcess || !System.Environment.UserInteractive || process.SessionId == 0)
                    throw new InvalidOperationException("Expected a new interactive RobotStudio process for this stage");
            }
            if (blank != Station.ActiveStation || blank.GraphicComponents.Any() ||
                blank.Irc5Controllers.Any() || blank.Connections.Count != 0)
                throw new InvalidOperationException("Expected a blank station");
            foreach (var name in new[] { "Output", "Reopened", "first.json", "reopened.json",
                                         "first.manifest.json", "reopened.manifest.json" })
                if (File.Exists(Local(name)) || Directory.Exists(Local(name)))
                    throw new InvalidOperationException("Reused workspace: " + name);
            Log("Session mode=" + Mode + " run=" + run + " pid=" + pid + " started=" + started + " workspace=" + Workspace);
        }

        static Recipe CheckedRecipe(byte[] bytes)
        {
            if (Hash(bytes) != stage["recipe"]) throw new InvalidOperationException("recipe.json SHA256 mismatch");
            var recipe = Recipe.Read(bytes);
            if (recipe.plan != stage["plan"] || !System.Text.RegularExpressions.Regex.IsMatch(recipe.name, @"\A[A-Za-z][A-Za-z0-9_]{0,30}\z"))
                throw new InvalidOperationException("Unexpected recipe plan or name");
            return recipe;
        }

        static async void Run(object sender, EventArgs args)
        {
            foreach (Form form in Application.OpenForms) if (form.Visible && form.Modal) return;
            var blank = Station.ActiveStation;
            if (blank == null) return;
            ((Timer)sender).Dispose();
            try
            {
                CheckLaunch(blank);
#if REOPEN
                var package = Local("candidate.rspag");
                if (Hash(package) != stage["package"] || Directory.EnumerateFiles(Workspace, Contract.Data, SearchOption.AllDirectories).Any() ||
                    Directory.EnumerateFiles(Workspace, Contract.Driver, SearchOption.AllDirectories).Any() ||
                    AppDomain.CurrentDomain.GetAssemblies().Any(a => String.Equals(a.GetName().Name, "AssemblyProcess", StringComparison.OrdinalIgnoreCase)))
                    throw new InvalidOperationException("Unexpected package or local process data before unpacking");
                destination = Local("Reopened");
                Log("Unpacking " + package + " in " + destination);
                var result = await StationServices.UnpackAndWorkAsync(package, destination, overwrite: false);
                if (!result.Success) throw new InvalidOperationException("Unpack & Work failed: " + result.Reason);
                if (blank == Station.ActiveStation) throw new InvalidOperationException("Unpack did not open a new station");
                var root = destination;
#else
                var package = Build(blank);
                var root = Local("Output");
#endif
                var station = Station.ActiveStation;
                if (station == null || station.FileInfo == null || !File.Exists(station.FileInfo.FullName) ||
                    !station.FileInfo.FullName.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase) ||
                    station.Irc5Controllers.Any()) throw new InvalidOperationException("Unexpected active station");
                var sc = station.GraphicComponents.OfType<SmartComponent>().Single();
                if (sc.Name != Contract.ProcessName || sc.CodeBehindLocation != Contract.Code)
                    throw new InvalidOperationException("Unexpected smart component or code behind");
                var component = Hash(Contract.AssetData(sc, Contract.Driver));
                var recipe = CheckedRecipe(Contract.AssetData(sc, Contract.Data));
                if (station.Name != recipe.name || !String.Equals(station.FileInfo.Name, recipe.name + ".rsstn", StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("Unexpected station name");
#if REOPEN
                if (component != stage["component"]) throw new InvalidOperationException("Embedded driver SHA256 mismatch");
                Log("Active unpacked station " + station.FileInfo.FullName + " component=" + component);
#else
                if (component != Hash(Local(Contract.Driver))) throw new InvalidOperationException("Driver SHA256 mismatch");
#endif
                await Observe(station, sc, recipe, package, component);
            }
            catch (Exception ex)
            {
                Log("FAILED " + ex);
                // Setup failures have no verified package or motion evidence. Never issue a success manifest.
                if (!File.Exists(Local(Mode + ".json")))
                {
                    try
                    {
                        Publish(Mode + ".json", new { ok = false, mode = Mode, run, pid, started,
                            error = ex.GetBaseException().Message, frames = new object[0] });
                    }
                    catch (Exception publishError) { Log("Could not publish failure: " + publishError); }
                }
            }
        }

        static double[] World(Matrix4 m)
        {
            var values = new double[16];
            for (int i = 0; i < 4; i++)
                for (int j = 0; j < 4; j++) values[4 * i + j] = m[j][i];
            return values;
        }

        static string JointName(JointType type)
        {
            if (type == JointType.Prismatic) return "prismatic";
            if (type == JointType.Rotational) return "revolute";
            throw new InvalidOperationException("Unknown native joint type " + type);
        }

        static Dictionary<string, Func<double[]>> LinkReaders(Mechanism mech, Model model)
        {
            var parts = mech.GraphicComponents.ToDictionary(p => p.Name);
            var owner = new Dictionary<string, string> { { "base", "base" } };
            foreach (var link in model.links)
                owner.Add(link.id, link.joint == "fixed" ? owner[link.parent] : link.id);
            var readers = new Dictionary<string, Func<double[]>>();
            foreach (var pair in owner)
            {
                var part = parts[pair.Value];
                var encoded = (string)mech.Attributes["RSQ_Link_" + pair.Key];
                var a = Json.Deserialize<double[]>(encoded);
                var offset = new Matrix4(new Vector3(a[0], a[4], a[8]), new Vector3(a[1], a[5], a[9]),
                    new Vector3(a[2], a[6], a[10]), new Vector3(a[3], a[7], a[11]));
                readers.Add(pair.Key, () => World(part.Transform.GlobalMatrix * offset));
                Log("Link " + pair.Key + " part=" + part.Name + " offset=" + encoded);
            }
            return readers;
        }

        // Only the observer drives the test waveform. Read the component's latch separately
        // from the measured input, including the final step that checks the last frame.
        sealed class InputTrial
        {
            readonly Choice spec;
            readonly IOSignal signal;
            readonly bool targetHigh;
            public object Result { get; private set; }

            public InputTrial(SmartComponent sc, Choice choice, bool high)
            {
                spec = choice;
                targetHigh = high;
                signal = Contract.Input(sc, spec.input);
                signal.Value = 0;
            }

            public void Record(int index, Dictionary<string, object> row)
            {
                bool observed = Contract.ReadBit(signal);
                row["inputs"] = new Dictionary<string, bool> { { signal.Name, observed } };
                bool expected = index > 0 && (targetHigh || index < spec.tick - 1);
                if (observed != expected)
                    throw new InvalidOperationException("Input mismatch at frame " + index + ", signal " + signal.Name +
                        ": expected=" + expected + ", actual=" + observed);

                // Queue the edge after the preceding sample so it survives a deferred I/O write.
                if (index == 0) signal.Value = 1;
                if (!targetHigh && index == spec.tick - 2) signal.Value = 0;
            }

            public Command[] CheckLatch(SmartComponent sc, int index, Command[] program)
            {
                var state = sc.StateCache;
                if (index < spec.tick)
                {
                    if (state.ContainsKey(Contract.ChoiceInput) || state.ContainsKey(Contract.ChoiceTick) ||
                        state.ContainsKey(Contract.ChoiceHigh))
                        throw new InvalidOperationException("Premature input selection at frame " + index);
                    return program;
                }
                if (!state.ContainsKey(Contract.ChoiceInput) || !state.ContainsKey(Contract.ChoiceTick) ||
                    !state.ContainsKey(Contract.ChoiceHigh))
                    throw new InvalidOperationException("Missing component input selection at frame " + index);
                var input = (string)state[Contract.ChoiceInput];
                int tick = (int)state[Contract.ChoiceTick];
                bool high = (bool)state[Contract.ChoiceHigh];
                if (Result == null)
                {
                    Result = new { input, tick, high };
                    Log("Component selection=" + Json.Serialize(Result) + " frame=" + index);
                    if (index != spec.tick) throw new InvalidOperationException("Missed input selection frame");
                }
                if (input != signal.Name || tick != spec.tick || high != targetHigh)
                    throw new InvalidOperationException("Component selection disagrees with observed input at frame " + index);
                return high ? spec.high : program;
            }
        }

        static async Task Observe(Station station, SmartComponent sc, Recipe r, string path, string component)
        {
            var package = Hash(path);
#if REOPEN
            if (package != stage["package"]) throw new InvalidOperationException("Candidate changed during unpack");
#endif
            var mech = station.GraphicComponents.OfType<Mechanism>().Single();
            var order = Contract.AxisOrder(mech, r.names);
            double[] lo, hi;
            mech.GetJointLimits(out lo, out hi);
            var kinds = mech.GetJointTypes();
            var types = order.Select(i => JointName(kinds[i])).ToArray();
            var limits = order.Select(i => new[] { lo[i], hi[i] }).ToArray();
            var tools = mech.GetFlanges().ToDictionary(f => f.Name);
            var links = LinkReaders(mech, r.assembly);
            if (!new HashSet<string>(tools.Keys).SetEquals(r.assembly.tools.Keys))
                throw new InvalidOperationException("Unexpected native flanges: " + String.Join(",", tools.Keys));
            Log("Native axes=" + String.Join(",", order) + " types=" + String.Join(",", types) +
                " limits=" + Json.Serialize(limits) + " tools=" + String.Join(",", tools.Keys));
            var frames = new List<Dictionary<string, object>>();
            var signals = Contract.Outputs(sc, r);
            Log("Digital outputs=" + String.Join(",", signals.Select(s => s.Name)) +
                " inputs=" + String.Join(",", sc.IOSignals.Where(s => s.IsInput).Select(s => s.Name)));
            string error = null;
            InputTrial trial = null;
            var program = r.frames;
            try
            {
                if (r.choice != null) trial = new InputTrial(sc, r.choice, Mode == "first");
                // A paused start and explicit steps keep even one-tick edges observable.
                Log("Starting paused simulation: frames=" + program.Length + " dt=" + r.dt +
                    (trial == null ? "" : " input=" + r.choice.input + " tick=" + r.choice.tick + " highFrames=" + r.choice.high.Length));
                await Simulator.StartAsync(true);
                Log("Started state=" + Simulator.State + " ms=" + Simulator.CurrentTime +
                    " keys=" + String.Join(",", sc.StateCache.Keys));
                int checkedIndex = -1;
                double previous = -1;
                while (checkedIndex < program.Length - 1)
                {
                    if (Station.ActiveStation != station) throw new InvalidOperationException("Active station changed");
                    double ms = Simulator.CurrentTime;
                    if (!(ms > previous) || ms > (program.Length + 2) * r.dt * 1000 + 1000)
                        throw new InvalidOperationException("Invalid or stalled simulation clock: " + ms);
                    previous = ms;
                    var state = sc.StateCache;
                    if (state.ContainsKey(Contract.Checked) && (int)state[Contract.Checked] > checkedIndex)
                    {
                        checkedIndex++;
                        if (checkedIndex != (int)state[Contract.Checked] || checkedIndex >= frames.Count)
                            throw new InvalidOperationException("Missed guard checkpoint " + checkedIndex);
                        var readings = (double[])state[Contract.Readings];
                        var guards = program[checkedIndex].guards;
                        if (readings.Length != guards.Length) throw new InvalidOperationException("Missing guard readings");
                        frames[checkedIndex]["guards"] = guards.Select((g, j) => new {
                            g.joint, g.value, g.tolerance, actual = readings[j], ms = (double)state[Contract.CheckTime],
                            ok = System.Math.Abs(readings[j] - g.value) <= g.tolerance
                        }).ToArray();
                    }
                    if (state.ContainsKey(Contract.Fault)) throw new InvalidOperationException((string)state[Contract.Fault]);
                    int index = state.ContainsKey(Contract.Index) ? (int)state[Contract.Index] : -1;
                    if (index == frames.Count)
                    {
                        var q = mech.GetJointValues();
                        var row = new Dictionary<string, object> {
                            { "index", index }, { "ms", ms }, { "q", order.Select(i => q[i]).ToArray() },
                            { "signals", signals.ToDictionary(s => s.Name, s => Convert.ToBoolean(s.Value)) },
                            { "tools", tools.ToDictionary(p => p.Key, p => World(p.Value.GlobalMatrix)) },
                            { "links", links.ToDictionary(p => p.Key, p => p.Value()) },
                            { "guards", new object[0] }
                        };
                        frames.Add(row);
                        if (trial != null) trial.Record(index, row);
                    }
                    else if (index != frames.Count - 1) throw new InvalidOperationException("Missed control frame " + frames.Count);
                    if (trial != null) program = trial.CheckLatch(sc, index, program);
                    if (checkedIndex < program.Length - 1) await Simulator.StepAsync();
                }
                if (frames.Count != program.Length || (trial != null && trial.Result == null))
                    throw new InvalidOperationException("Incomplete native trace");
            }
            catch (Exception ex)
            {
                error = ex.GetBaseException().Message;
                Log("FAILED after " + frames.Count + " frames: " + ex);
            }
            if (Hash(path) != package || Hash(Local("stage.json")) != stageHash ||
                Hash(Contract.AssetData(sc, Contract.Driver)) != component || Hash(Contract.AssetData(sc, Contract.Data)) != stage["recipe"])
                throw new InvalidOperationException("Session inputs changed during playback");
            var plan = stage["plan"];
            var recipe = stage["recipe"];
            var mode = Mode;
            var trace = new Dictionary<string, object> {
                { "ok", error == null }, { "mode", mode }, { "run", run }, { "plan", plan }, { "recipe", recipe },
                { "package", package }, { "component", component }, { "name", r.name }, { "names", r.names },
                { "limits", limits }, { "types", types }, { "frames", frames }, { "error", error }
            };
            if (trial != null && trial.Result != null) trace["choice"] = trial.Result;
            Publish(mode + ".json", trace);
            Log("Recorded " + mode + " frames=" + frames.Count + " ok=" + (error == null));
            Publish(mode + ".manifest.json", new { mode, run, plan, recipe, package, component,
                trace = Hash(Local(mode + ".json")), log = Hash(Local("build.log")), pid, started,
                workspace = Workspace, destination });
        }
    }
}
