#!/usr/bin/env dotnet
#:include Contract.cs
#:include AssemblyProcess.cs
#:property PublishAot=false
#:property Nullable=disable
#:property ImplicitUsings=disable

// Test-only host for the actual code-behind. Excluded from both RobotStudio builds.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using ABB.Robotics.RobotStudio.Stations;

namespace System.Web.Script.Serialization
{
    public class JavaScriptSerializer
    {
        public int MaxJsonLength { get; set; }
        public T Deserialize<T>(string text) { return JsonSerializer.Deserialize<T>(text); }
    }
}

namespace ABB.Robotics.RobotStudio.Stations
{
    public abstract class SmartComponentCodeBehind
    {
        public abstract void OnSimulationStart(SmartComponent sc);
        public abstract double QuerySimulationStep(SmartComponent sc, double previousTime);
        public abstract void OnSimulationStep(SmartComponent sc, double currentTime, double previousTime);
    }

    public enum IOSignalType { DigitalInput, DigitalOutput }

    public class IOSignal(string name, IOSignalType type)
    {
        public string Name => name;
        public IOSignalType SignalType => type;
        public bool IsInput => type == IOSignalType.DigitalInput;
        public int Writes { get; private set; }
        public int Reads { get; private set; }
        public object Value { get { Reads++; return field; } set { field = value; Writes++; } } = 0;
    }

    public class Asset(byte[] bytes)
    {
        public string Name => "recipe.json";
        public byte[] GetData() => bytes;
    }

    public class SmartComponent(byte[] bytes)
    {
        public Asset[] Assets = [new Asset(bytes)];
        public List<IOSignal> IOSignals = [];
        public Dictionary<string, object> StateCache = [];
    }

    public record Part(string Name, int Index);

    public class Mechanism
    {
        public Part[] GraphicComponents = [new Part("Swing", 1), new Part("Slide", 0)];
        public int NumActiveJoints => 2;
        public bool GetParentJoint(Part p, out int i) { i = p.Index; return true; }
        public double[] Position = [9, 9];
        public int Writes;
        public bool SetJointValues(double[] values, bool controller)
        {
            if (controller) throw new InvalidOperationException("Unexpected VC command");
            Writes++;
            Position = values;
            return true;
        }
        public double[] GetJointValues() => Position;
    }

    public class Station
    {
        public static Station ActiveStation;
        public Mechanism[] GraphicComponents = [new Mechanism()];
    }
}

namespace RSQ
{
    static class OfflineChecks
    {
        static void Check(bool condition, string message)
        {
            if (!condition) throw new InvalidOperationException(message);
        }

        static Command Frame(int i, bool permit, bool acquire, params Guard[] guards) => new Command {
            t = i * 0.02, q = [i, i * 0.01], guards = guards,
            signals = new() { ["Permit"] = permit, ["Acquire"] = acquire }
        };

        static Recipe Sample() => new Recipe {
            dt = 0.02, names = ["Swing", "Slide"],
            assembly = new Model { links = [new LinkSpec { id = "Swing", joint = "revolute" },
                new LinkSpec { id = "Slide", joint = "prismatic" }] },
            frames = [Frame(0, false, false), Frame(1, true, false,
                new Guard { joint = 1, value = 0.01, tolerance = 1e-5 }),
                Frame(2, true, true), Frame(3, false, false)]
        };

        static Recipe Branches(int lowLength = 6, int highLength = 8, int tick = 3)
        {
            var r = Sample();
            Command[] Path(int length, bool high)
            {
                var path = new Command[length];
                for (int i = 0; i < length; i++)
                {
                    path[i] = Frame(i, i <= tick, high && i > tick);
                    if (high && i > tick) path[i].q[0] = -i;
                }
                path[tick].guards = high
                    ? [new Guard { joint = 1, value = tick * 0.01, tolerance = 1e-5 }]
                    : [new Guard { joint = 0, value = tick, tolerance = 1e-5 }];
                return path;
            }
            r.frames = Path(lowLength, false);
            r.choice = new Choice { input = "PartOK", tick = tick, high = Path(highLength, true) };
            return r;
        }

        sealed class Run
        {
            readonly AssemblyProcess driver = new();
            readonly SmartComponent sc;
            public readonly IOSignal Input;
            public readonly IOSignal Hold = new(Contract.Hold, IOSignalType.DigitalInput);
            public readonly IOSignal Permit = new("Permit", IOSignalType.DigitalOutput);
            public readonly IOSignal Acquire = new("Acquire", IOSignalType.DigitalOutput);
            public readonly Mechanism Axis;
            public readonly List<double> Applied = [];
            public double HeldMs;
            public Dictionary<string, object> State => sc.StateCache;
            public int Index => (int)State[Contract.Index];
            public string Fault => (string)State.GetValueOrDefault(Contract.Fault);
            public double Time;
            public double Next => driver.QuerySimulationStep(sc, Time);
            public Run(bool held = false, Recipe recipe = null)
            {
                recipe ??= Sample();
                sc = new SmartComponent(JsonSerializer.SerializeToUtf8Bytes(recipe));
                Station.ActiveStation = new Station();
                Axis = Station.ActiveStation.GraphicComponents[0];
                sc.IOSignals.AddRange([Permit, Acquire]);
                Check(Contract.Outputs(sc, Sample()).Length == 2, "Observer rejected legacy outputs");
                sc.IOSignals.Add(Hold);
                if (recipe.choice != null)
                {
                    Input = new IOSignal(recipe.choice.input, IOSignalType.DigitalInput);
                    sc.IOSignals.Add(Input);
                }
                Check(Contract.Outputs(sc, recipe).All(s => !s.IsInput), "Input in planned outputs");
                Hold.Value = held ? 1 : 0;
                Restart();
            }
            public void Restart()
            {
                Time = HeldMs = 0;
                Applied.Clear();
                driver.OnSimulationStart(sc);
                if (Index == 0) Applied.Add(0);
            }
            public void Step(double ms)
            {
                int before = Index;
                if (Convert.ToBoolean(Hold.Value)) HeldMs += ms - Time;
                driver.OnSimulationStep(sc, ms, Time);
                if (Index != before) Applied.Add(ms);
                Time = ms;
            }
            public void At(int index, int writes)
            {
                Check(Fault == null && Index == index, Fault ?? "Wrong index at " + Time);
                Check(Axis.Writes == writes && Permit.Writes == writes && Acquire.Writes == writes,
                    "Unexpected write at " + Time);
            }
        }

        static void CheckPause()
        {
            var r = new Run();
            r.At(0, 1);
            r.Step(20);
            r.Step(27);
            r.At(1, 2);
            r.Hold.Value = 1;
            r.Step(35);
            r.Step(75);
            r.At(1, 2);
            Check(r.Axis.Position.SequenceEqual(new[] { 0.01, 1.0 }) && r.Next == 13, "Paused mid-period");
            r.Hold.Value = 0;
            r.Step(87);
            r.At(1, 2);
            Check(r.Next == 1, "Remaining time lost");
            r.Step(88);
            r.At(2, 3);
            Check((int)r.Acquire.Value == 1 && (double)r.State[Contract.CheckTime] == 88, "Guard or rising edge");
            r.Hold.Value = 1;
            r.Step(108);
            r.Step(128);
            r.At(2, 3);
            r.Hold.Value = 0;
            r.Step(148);
            r.Step(168);
            r.At(3, 4);
            Check((int)r.Acquire.Value == 0 && (int)r.State[Contract.Checked] == 3, "Falling edge or last frame");
            Check(r.Applied.SequenceEqual(new double[] { 0, 20, 88, 148 }) && r.HeldMs == 88, "Paused schedule");
            Console.WriteLine($"PASS pause: applied_ms=[{string.Join(",", r.Applied)}] held_ms={r.HeldMs}");
        }

        static void CheckInitialHold()
        {
            var r = new Run(true);
            r.Step(80);
            r.At(-1, 0);
            Check(r.Axis.Position[0] == 9, "Initial hold moved the axis");
            r.Hold.Value = 0;
            r.Step(100);
            r.Step(119);
            r.At(0, 1);
            r.Step(120);
            r.At(1, 2);
            Check(r.Applied.SequenceEqual(new double[] { 100, 120 }), "Initial hold shifted frame zero");
            Console.WriteLine($"PASS pre-start hold: initial_writes=0 applied_ms=[{string.Join(",", r.Applied)}]");
        }

        static void CheckMismatch(bool duringHold)
        {
            var r = new Run();
            r.Step(20);
            r.Hold.Value = duringHold ? 1 : 0;
            var changed = duringHold ? r.Permit : r.Acquire;
            var expected = (int)changed.Value;
            changed.Value = 1 - expected;
            r.Step(duringHold ? 25 : 40);
            var fault = r.Fault;
            Check(fault != null && fault.Contains("frame 1, signal " + changed.Name) &&
                fault.Contains($"expected={expected}, actual={1 - expected}"), "Wrong mismatch diagnostic");
            Check(changed.Writes == 3 && r.Axis.Writes == 2 && r.Index == 1, "Fault was overwritten");
            changed.Value = expected;
            r.Hold.Value = 0;
            r.Step(60);
            r.Step(80);
            Check(r.Index == 1 && r.Axis.Writes == 2 && changed.Writes == 4 && r.Fault == fault, "Fault resumed");
            r.Restart();
            Check(r.Index == 0 && r.Fault == null, "Restart did not clear fault");
            Console.WriteLine("PASS latched: " + fault);
        }

        static void CheckChoice(bool high, int lowLength, int highLength, int tick)
        {
            var recipe = Branches(lowLength, highLength, tick);
            var r = new Run(recipe: recipe);
            var path = high ? recipe.choice.high : recipe.frames;
            r.At(0, 1);
            r.Input.Value = 1;
            for (int i = 1; i < tick; i++)
            {
                if (!high && i == tick - 1) r.Input.Value = 0;
                r.Step(i * 20);
                r.At(i, i + 1);
            }
            r.Hold.Value = 1;
            r.Step(tick * 20 + 20);
            r.At(tick - 1, tick);
            Check(r.Input.Reads == 0 && !r.State.ContainsKey(Contract.ChoiceHigh), "Choice sampled before Apply");
            r.Hold.Value = 0;
            r.Step(r.Time + 19);
            Check(r.Next == 1 && r.Input.Reads == 0, "Sampled on short substep");
            r.Step(r.Time + 1);
            r.At(tick, tick + 1);
            Check(r.Input.Reads == 1 && (string)r.State[Contract.ChoiceInput] == "PartOK" &&
                (int)r.State[Contract.ChoiceTick] == tick && (bool)r.State[Contract.ChoiceHigh] == high,
                "Driver did not publish the actual input at tick");
            // Reverse the input immediately to distinguish a one-shot latch from polling.
            r.Input.Value = high ? 0 : 1;
            r.Hold.Value = 1;
            r.Step(r.Time + 40);
            r.At(tick, tick + 1);
            r.Hold.Value = 0;
            for (int i = tick; i < path.Length; i++)
            {
                r.At(i, i + 1);
                Check(r.Axis.Position.SequenceEqual(path[i].q.Reverse()) &&
                    Convert.ToBoolean(r.Acquire.Value) == path[i].signals["Acquire"], "Wrong branch motion or output");
                r.Step(r.Time + 20);
                Check((int)r.State[Contract.Checked] == i, "Missed selected guard checkpoint");
                if (i == tick) Check(((double[])r.State[Contract.Readings]).Single() == path[i].guards[0].value,
                    "Used the other branch's guard at tick");
            }
            r.At(path.Length - 1, path.Length);
            Check(r.Next == 0 && r.Input.Reads == 1 && (bool)r.State[Contract.ChoiceHigh] == high,
                "Wrong branch length or repeated sample");
            r.Restart();
            Check(!r.State.ContainsKey(Contract.ChoiceHigh) && !r.State.ContainsKey(Contract.ChoiceInput) &&
                !r.State.ContainsKey(Contract.ChoiceTick), "Stale choice on restart");
            for (int i = 1; i <= tick; i++) r.Step(i * 20);
            Check(r.Input.Reads == 2 && (bool)r.State[Contract.ChoiceHigh] != high, "Restart reused old choice");
            Console.WriteLine($"PASS choice: high={high} tick={tick} frames={path.Length} reads_per_run=1");
        }

        static void CheckChoiceFaults()
        {
            var r = new Run(recipe: Branches());
            r.Input.Value = 1;
            for (int i = 1; i <= 3; i++) r.Step(i * 20);
            r.Axis.Position[0] += 0.1;
            r.Step(80);
            Check(r.Index == 3 && r.Fault.Contains("Guard failed at frame 3, joint Slide") &&
                (int)r.Acquire.Value == 0, "Choice tick guard failed to block motion");
            r.Restart();
            for (int i = 1; i <= 4; i++) r.Step(i * 20);
            r.Hold.Value = 1;
            r.Acquire.Value = 0;
            r.Step(100);
            Check(r.Index == 4 && r.Fault.Contains("Output mismatch at frame 4, signal Acquire"),
                "Held output did not use high program");
            r.Acquire.Value = 1;
            r.Hold.Value = 0;
            r.Step(120);
            Check(r.Index == 4 && r.Fault != null, "Choice fault did not latch");
            r.Restart();
            r.Input.Value = 2;
            for (int i = 1; i <= 3; i++) r.Step(i * 20);
            Check(r.Index == 2 && r.Fault.Contains("Invalid digital input PartOK") &&
                !r.State.ContainsKey(Contract.ChoiceHigh), "Non-binary input selected a path");
            Console.WriteLine("PASS choice faults: tick guard, held output mismatch, invalid DI");
        }

        static void CheckChoiceValidation()
        {
            Action<Recipe>[] changes = [
                r => r.choice.input = "rsq_Hold", r => r.choice.input = "ACQUIRE",
                r => r.choice.tick = 2, r => r.choice.tick = r.frames.Length,
                r => r.choice.high = r.choice.high[..3], r => r.choice.high[3].q[0] += 1,
                r => r.choice.high[3].signals["Acquire"] = true,
                r => r.choice.high[2].guards = [new Guard { joint = 1 }],
                r => r.choice.high[4].signals.Remove("Permit"), r => r.choice.high[5].t = 0,
                r => r.choice.high[4].guards = [new Guard { joint = 2 }]
            ];
            foreach (var change in changes)
            {
                var recipe = Branches();
                change(recipe);
                try { Recipe.Read(JsonSerializer.SerializeToUtf8Bytes(recipe)); }
                catch (InvalidOperationException) { continue; }
                throw new InvalidOperationException("Malformed choice was accepted");
            }
            Console.WriteLine($"PASS choice validation: rejected={changes.Length}");
        }

        public static void Main()
        {
            CheckPause();
            CheckInitialHold();
            CheckMismatch(false);
            CheckMismatch(true);
            CheckChoice(true, 6, 8, 3);
            CheckChoice(false, 6, 8, 3);
            CheckChoice(true, 10, 7, 6);
            CheckChoice(false, 7, 10, 6);
            CheckChoiceFaults();
            CheckChoiceValidation();
            var r = new Run();
            r.Step(20);
            r.Axis.Position[0] += 0.001;
            r.Step(40);
            Check(r.Index == 1 && r.Fault.Contains("Guard failed at frame 1") && (int)r.Acquire.Value == 0, "Guard bypass");
            Console.WriteLine("PASS drift: " + r.Fault);
            r = new Run();
            for (int i = 1; i <= 4; i++) r.Step(i * 20);
            r.At(3, 4);
            Check((int)r.State[Contract.Checked] == 3 && r.Applied.SequenceEqual(new double[] { 0, 20, 40, 60 }),
                "Wrong schedule or missed final checkpoint");
            Console.WriteLine("PASS no hold: outputs only, legacy and new station inputs, 4 frames and final checkpoint");
        }
    }
}
