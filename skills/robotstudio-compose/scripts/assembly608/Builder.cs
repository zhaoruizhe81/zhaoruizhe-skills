using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio.Stations;
using ABB.Robotics.RobotStudio.Stations.Forms;

namespace RSQ
{
    public static partial class AssemblyObserver
    {
        static Matrix4 Pose(double[] p)
        {
            return new Matrix4(new Vector3(p[0], p[1], p[2]), new Vector3(p[3], p[4], p[5]));
        }

        static Body Solid(Shape shape, Matrix4 origin)
        {
            var center = origin * Pose(shape.pose);
            var s = shape.size;
            if (shape.kind == "box")
            {
                var corner = new Vector3(-s[0] / 2, -s[1] / 2, -s[2] / 2);
                return Body.CreateSolidBox(center * new Matrix4(corner), new Vector3(s[0], s[1], s[2]));
            }
            if (shape.kind == "cylinder")
                return Body.CreateSolidCylinder(center * new Matrix4(new Vector3(0, 0, -s[1] / 2)), s[0], s[1]);
            throw new InvalidOperationException("Unknown solid " + shape.kind);
        }

        static Mechanism CreateMechanism(Station station, Recipe recipe)
        {
            var model = recipe.assembly;
            var mb = new MechanismBuilder(MechanismType.Other) {
                Name = recipe.name, ModelName = recipe.name, BaseFrame = Matrix4.Identity
            };
            // All solids, joint axes and flange offsets start in the same q=0 model frame.
            var root = new Part { Name = "base" };
            var zero = new Dictionary<string, Matrix4> { { "base", Matrix4.Identity } };
            var owner = new Dictionary<string, Part> { { "base", root } };
            var parts = new List<Part> { root };
            foreach (var link in model.links)
            {
                var origin = zero[link.parent] * Pose(link.origin);
                zero.Add(link.id, origin);
                var part = owner[link.parent];
                if (link.joint != "fixed")
                {
                    part = new Part { Name = link.id };
                    parts.Add(part);
                }
                owner.Add(link.id, part);
                for (int i = 0; i < link.shapes.Length; i++)
                {
                    var body = Solid(link.shapes[i], origin);
                    body.Name = link.id + "_" + (i + 1);
                    part.Bodies.Add(body);
                }
            }
            var colors = new[] { Color.SlateGray, Color.DarkOrange, Color.SteelBlue, Color.SeaGreen, Color.IndianRed };
            for (int i = 0; i < parts.Count; i++)
            {
                parts[i].Color = colors[i % colors.Length];
                mb.AddLink(parts[i].Name, parts[i]);
            }
            mb.BaseLink = root.Name;
            var active = model.links.Where(l => l.joint != "fixed").ToArray();
            foreach (var link in active)
            {
                var origin = zero[link.id];
                var a = link.axis;
                var end = (origin * new Matrix4(new Vector3(a[0], a[1], a[2]))).Translation;
                if (link.joint != "prismatic" && link.joint != "revolute")
                    throw new InvalidOperationException("Unknown joint " + link.joint);
                var type = link.joint == "prismatic" ? JointType.Prismatic : JointType.Rotational;
                mb.AddJoint(link.id, owner[link.parent].Name, link.id, origin.Translation, end, type, true);
                mb.SetJointLimit(link.id, link.limits[0], link.limits[1]);
                Log("Joint " + link.id + " parent=" + owner[link.parent].Name + " type=" + type +
                    " axis=" + origin.Translation + " -> " + end);
            }
            foreach (var pair in model.tools)
            {
                var t = pair.Value;
                mb.AddFlange(pair.Key, owner[t.link].Name, zero[t.link] * Pose(t.pose), false);
            }
            mb.SetSyncJointPosition(new double[active.Length]);
            mb.SetJointMask(Enumerable.Range(0, System.Math.Max(6, active.Length))
                .Select(i => i < active.Length ? 1 : 0).ToArray());
            Log("Compiling mechanism with " + parts.Count + " rigid links and " + model.tools.Count + " flanges");
            var mechanism = mb.CompileMechanism();
            mechanism.Name = recipe.name;
            station.GraphicComponents.Add(mechanism);
            mechanism.Transform.GlobalMatrix = Pose(model.@base ?? new double[6]);
            var order = Contract.AxisOrder(mechanism, recipe.names);
            // CompileMechanism rebuilds the links and drops ordinary frames in 6.08.
            // Calibrate against the compiled parts once, before moving to home.
            var native = mechanism.GraphicComponents.ToDictionary(p => p.Name);
            var q0 = mechanism.GetJointValues();
            Log("Compiled parts=" + String.Join(",", native.Keys) + " initial q=" + Json.Serialize(q0));
            if (q0.Length != order.Length || q0.Any(q => !(System.Math.Abs(q) < 1e-10)))
                throw new InvalidOperationException("Expected the compiled mechanism at its zero position");
            foreach (var entry in zero)
            {
                var part = native[owner[entry.Key].Name];
                var measured = part.Transform.GlobalMatrix;
                var offset = measured.InverseRigid() * mechanism.Transform.GlobalMatrix * entry.Value;
                var encoded = Json.Serialize(World(offset));
                mechanism.Attributes.Add("RSQ_Link_" + entry.Key, encoded);
                Log("Calibrated " + entry.Key + " part=" + part.Name + " zero=" +
                    Json.Serialize(World(measured)) + " offset=" + encoded);
            }
            var home = Contract.NativeOrder(active.Select(l => l.home).ToArray(), order);
            mechanism.SetHomePosition(home);
            if (!mechanism.SetJointValues(home, false)) throw new InvalidOperationException("Home position rejected");
            return mechanism;
        }

        static void AddAsset(SmartComponent process, string name, byte[] data)
        {
            var asset = new Asset { Name = name, AllowSave = true };
            asset.SetData(data);
            process.Assets.Add(asset);
        }

        static void AddInput(SmartComponent process, string name)
        {
            process.IOSignals.Add(new IOSignal(name, IOSignalType.DigitalInput) {
                AutoReset = false, ReadOnly = false, UIVisible = true, Value = 0
            });
        }

        static string Build(Station station)
        {
            var data = File.ReadAllBytes(Local(Contract.Data));
            var recipe = CheckedRecipe(data);
            station.Name = recipe.name;
            Log("Building " + recipe.name + " with " + recipe.assembly.links.Length + " links");
            var mechanism = CreateMechanism(station, recipe);
            int n = 0;
            foreach (var shape in recipe.obstacles ?? new Shape[0])
            {
                var part = new Part { Name = "RSQ_Obstacle_" + (++n) };
                part.Bodies.Add(Solid(shape, Matrix4.Identity));
                part.Color = Color.DarkGray;
                station.GraphicComponents.Add(part);
            }
            var process = new SmartComponent { Name = Contract.ProcessName };
            AddAsset(process, Contract.Driver, File.ReadAllBytes(Local(Contract.Driver)));
            AddAsset(process, Contract.Data, data);
            station.GraphicComponents.Add(process);
            foreach (var name in recipe.Signals())
            {
                if (String.Equals(name, Contract.Hold, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException(Contract.Hold + " is reserved for the hold input");
                process.IOSignals.Add(new IOSignal(name, IOSignalType.DigitalOutput));
            }
            AddInput(process, Contract.Hold);
            if (recipe.choice != null) AddInput(process, recipe.choice.input);
            process.CodeBehindLocation = Contract.Code;
            Log("Initializing " + Contract.Code);
            process.InitializeCodeBehind();
            station.SimulationConfigurations[0].SimulatedObjects.Add(process);
            Station.UpdateGraphics();
            var view = GraphicControl.ActiveGraphicControl;
            var bounds = mechanism.GetBoundingBox(true);
            if (view != null && bounds.IsValid())
            {
                var center = bounds.Center();
                var r = System.Math.Max(0.05, bounds.Corners().Max(v => Enumerable.Range(0, 3)
                    .Max(i => System.Math.Abs(v[i] - center[i]))));
                view.LookAt = center;
                view.LookFrom = center + new Vector3(4 * r, -6 * r, 4 * r);
                view.Update();
            }
            var output = Local("Output");
            Directory.CreateDirectory(output);
            Log("Saving station in " + output);
            station.SaveAs(Path.Combine(output, recipe.name + ".rsstn"));
            var package = Path.Combine(output, recipe.name + ".rspag");
            Log("Packing " + package);
            var result = StationServices.PackAndGo(station, package);
            if (!result.Success) throw new InvalidOperationException("Pack & Go failed: " + result.Reason);
            Log("Packed " + package);
            return package;
        }
    }
}
