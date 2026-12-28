using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;
using ABB.Robotics.RobotStudio.Stations;

namespace RSQ
{
    internal sealed class Recipe
    {
        public string name { get; set; }
        public string plan { get; set; }
        public Model assembly { get; set; }
        public Shape[] obstacles { get; set; }
        public string[] names { get; set; }
        public double dt { get; set; }
        public Command[] frames { get; set; }
        public Choice choice { get; set; }

        public static Recipe Read(byte[] data)
        {
            var json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
            var r = json.Deserialize<Recipe>(new UTF8Encoding(false, true).GetString(data));
            if (r.frames.Length == 0 || !(r.dt > 0) || r.names.Length == 0 ||
                !r.names.SequenceEqual(r.assembly.links.Where(l => l.joint != "fixed").Select(l => l.id)))
                throw new InvalidOperationException("Invalid frame count, time step or axis order");
            var outputs = r.Signals();
            r.ValidateFrames(r.frames, outputs);
            var c = r.choice;
            if (c == null) return r;
            if (String.IsNullOrWhiteSpace(c.input) || String.Equals(c.input, Contract.Hold, StringComparison.OrdinalIgnoreCase) ||
                outputs.Any(name => String.Equals(c.input, name, StringComparison.OrdinalIgnoreCase)))
                throw new InvalidOperationException("Invalid or conflicting choice input: " + c.input);
            if (c.high == null || c.tick < 3 || c.tick >= r.frames.Length || c.tick >= c.high.Length)
                throw new InvalidOperationException("Choice tick must be at least 3 and present in both programs");
            r.ValidateFrames(c.high, outputs);
            for (int i = 0; i <= c.tick; i++)
            {
                var low = r.frames[i];
                var high = c.high[i];
                if (!low.q.SequenceEqual(high.q) || outputs.Any(s => low.signals[s] != high.signals[s]))
                    throw new InvalidOperationException("Choice motion or output differs at shared frame " + i);
                // At tick the new path already owns the outgoing guard checkpoint.
                if (i == c.tick) break;
                if (low.guards.Length != high.guards.Length)
                    throw new InvalidOperationException("Choice guards differ before tick at frame " + i);
                for (int j = 0; j < low.guards.Length; j++)
                {
                    var a = low.guards[j];
                    var b = high.guards[j];
                    if (a.joint != b.joint || a.value != b.value || a.tolerance != b.tolerance)
                        throw new InvalidOperationException("Choice guards differ before tick at frame " + i);
                }
            }
            return r;
        }

        void ValidateFrames(Command[] program, string[] outputs)
        {
            for (int i = 0; i < program.Length; i++)
            {
                var f = program[i];
                if (f.guards == null) f.guards = new Guard[0];
                if (f.q.Length != names.Length || !(System.Math.Abs(f.t - i * dt) <= 1e-7) ||
                    f.guards.Any(g => g.joint < 0 || g.joint >= names.Length || !(g.tolerance >= 0)))
                    throw new InvalidOperationException("Invalid control frame " + i);
                if (f.signals.Count != outputs.Length || outputs.Any(s => !f.signals.ContainsKey(s)))
                    throw new InvalidOperationException("Incomplete signal snapshot at frame " + i);
            }
        }

        public string[] Signals()
        {
            return frames.SelectMany(f => f.signals.Keys).Distinct().OrderBy(s => s, StringComparer.Ordinal).ToArray();
        }
    }

    internal sealed class Choice
    {
        public string input { get; set; }
        public int tick { get; set; }
        public Command[] high { get; set; }
    }

    internal sealed class Model
    {
        public double[] @base { get; set; }
        public LinkSpec[] links { get; set; }
        public Dictionary<string, Tool> tools { get; set; }
    }

    internal sealed class LinkSpec
    {
        public string id { get; set; }
        public string parent { get; set; }
        public string joint { get; set; }
        public double[] origin { get; set; }
        public double[] axis { get; set; }
        public double[] limits { get; set; }
        public double home { get; set; }
        public Shape[] shapes { get; set; }
    }

    internal sealed class Shape
    {
        public string kind { get; set; }
        public double[] pose { get; set; }
        public double[] size { get; set; }
    }

    internal sealed class Tool
    {
        public string link { get; set; }
        public double[] pose { get; set; }
    }

    internal sealed class Command
    {
        public double t { get; set; }
        public double[] q { get; set; }
        public Dictionary<string, bool> signals { get; set; }
        public Guard[] guards { get; set; }
    }

    internal sealed class Guard
    {
        public int joint { get; set; }
        public double value { get; set; }
        public double tolerance { get; set; }
    }

    internal static class Contract
    {
        public const string ProcessName = "RSQ_Process";
        public const string Driver = "AssemblyProcess.dll";
        public const string Code = "RSQ.AssemblyProcess, AssemblyProcess.dll";
        public const string Data = "recipe.json";
        public const string Hold = "RSQ_Hold";
        public const string Index = "RSQ.Applied";
        public const string Checked = "RSQ.Checked";
        public const string Readings = "RSQ.Readings";
        public const string CheckTime = "RSQ.CheckTime";
        public const string Fault = "RSQ.Fault";
        public const string ChoiceInput = "RSQ.ChoiceInput";
        public const string ChoiceTick = "RSQ.ChoiceTick";
        public const string ChoiceHigh = "RSQ.ChoiceHigh";

        public static byte[] AssetData(SmartComponent sc, string name)
        {
            return sc.Assets.Cast<Asset>().Single(a => a.Name == name).GetData();
        }

        public static IOSignal[] Outputs(SmartComponent sc, Recipe recipe)
        {
            var outputs = sc.IOSignals.Where(s => !s.IsInput).OrderBy(s => s.Name, StringComparer.Ordinal).ToArray();
            if (outputs.Any(s => s.SignalType != IOSignalType.DigitalOutput) ||
                !outputs.Select(s => s.Name).SequenceEqual(recipe.Signals()))
                throw new InvalidOperationException("Native outputs do not match recipe signals");
            return outputs;
        }

        public static IOSignal Input(SmartComponent sc, string name)
        {
            return sc.IOSignals.Single(s => s.Name == name && s.IsInput && s.SignalType == IOSignalType.DigitalInput);
        }

        public static bool ReadBit(IOSignal input)
        {
            var raw = input.Value;
            double value = Convert.ToDouble(raw);
            if (raw == null || (value != 0 && value != 1))
                throw new InvalidOperationException("Invalid digital input " + input.Name + ": " + (raw ?? "null"));
            return value == 1;
        }

        // RobotStudio may number branches differently from the source's topological order.
        public static int[] AxisOrder(Mechanism mechanism, string[] names)
        {
            var parts = mechanism.GraphicComponents.ToDictionary(p => p.Name);
            var order = new int[names.Length];
            for (int i = 0; i < names.Length; i++)
            {
                if (!mechanism.GetParentJoint(parts[names[i]], out order[i]))
                    throw new InvalidOperationException("Missing native joint for " + names[i]);
            }
            if (mechanism.NumActiveJoints != names.Length ||
                !order.OrderBy(i => i).SequenceEqual(Enumerable.Range(0, names.Length)))
                throw new InvalidOperationException("Native axis mapping is not one-to-one");
            return order;
        }

        public static double[] NativeOrder(double[] q, int[] order)
        {
            var native = new double[order.Length];
            for (int i = 0; i < order.Length; i++) native[order[i]] = q[i];
            return native;
        }
    }
}
