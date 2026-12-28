using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio.Environment;
using ABB.Robotics.RobotStudio.Stations;
using ABB.Robotics.RobotStudio.Stations.Forms;
using ABBInternal.Controller.SystemFromLayout;
using ABBInternal.Controller.SystemFromLayout.Model;
using ABBInternal.Controller.SystemFromLayout.SystemBuilder;
using RobotStudio.Services.Systems;
using RobotStudio.Services.Systems.Gandalf;
using RobotStudio.Services.RobApi;
using RobotStudio.Services.RobApi.RobApi1;

namespace SprayPallet
{
    public static partial class CellBuilder
    {
        private static readonly string Workspace = Path.GetDirectoryName(typeof(CellBuilder).Assembly.Location);
        public static void AddinMain()
        {
            using (var log = new StreamWriter(File.Open(Path.Combine(Workspace, "build.log"), FileMode.CreateNew)))
                log.WriteLine("Add-in loaded.");
            UIEnvironment.Idle += BuildOnIdle;
        }

        private static void BuildOnIdle(object sender, EventArgs args)
        {
            UIEnvironment.Idle -= BuildOnIdle;
            var timer = new Timer { Interval = 1500 };
            timer.Tick += RunBuild;
            timer.Start();
        }

        private static async void RunBuild(object sender, EventArgs args)
        {
            foreach (Form form in Application.OpenForms)
            {
                if (form.Visible && form.Modal)
                    return;
            }
            if (Station.ActiveStation == null)
                return;
            ((Timer)sender).Dispose();
            try
            {
                CheckSession(Station.ActiveStation);
#if REOPEN
                await VerifyPackage(Path.Combine(Workspace, "candidate.rspag"));
#else
                await Build();
#endif
            }
            catch (Exception error)
            {
                Log("FAILED " + error);
            }
        }

#if REOPEN
        private static async Task VerifyPackage(string package)
        {
            var destination = Path.Combine(Workspace, "Reopened", DateTime.Now.ToString("yyyyMMdd-HHmmss"));
            var result = await StationServices.UnpackAndWorkAsync(package, destination, overwrite: false);
            if (!result.Success)
                throw new InvalidOperationException("Unpack & Work failed: " + result.Reason);
            var station = Station.ActiveStation;
            CheckUnpacked(station, destination);
            Log("Reopened " + package + " in " + destination);
            var controllers = station.Irc5Controllers.ToArray();
            if (controllers.Length != Recipe.Controllers.Length)
                throw new InvalidOperationException("Controller count mismatch");
            var deadline = DateTime.UtcNow.AddMinutes(3);
            // The motion planner can still be starting after the task list first appears.
            var stable = 0;
            while (stable < 12)
            {
                if (DateTime.UtcNow >= deadline)
                    throw new InvalidOperationException("Virtual controllers not ready: " + string.Join(", ",
                        controllers.Select(controller => controller.Name + "=" + controller.SystemState)));
                await Task.Delay(1000);
                stable = controllers.All(IsControllerReady) ? stable + 1 : 0;
            }
            Log("Reopened virtual controllers ready: " + string.Join(", ", controllers.Select(controller => controller.Name)));
            await Observe(station, package, "reopened");
        }
#endif

        private static bool IsControllerReady(RsIrc5Controller controller)
        {
            var connection = controller.ControllerConnection == null ? null :
                controller.ControllerConnection.RobConnection as RobControllerConnection;
            return connection != null && connection.IsConnected && connection.InfoStream != null &&
                (Recipe.Shared ? controller.Tasks.Count() >= 2 : controller.Tasks.Any());
        }

        // Both RAPID tasks use the same controller-wide EIO namespace in MultiMove.
        private static string ControllerSignal(bool spray, string signal)
        {
            if (Recipe.Shared && spray)
            {
                if (signal == "diPart") return "diPaint";
                if (signal == "doDone") return "doPaintDone";
            }
            return signal;
        }

#if !REOPEN
        private static async Task Build()
        {
            var station = Station.ActiveStation;
            station.Name = Recipe.Name;
            var library = Path.Combine(File.ReadAllText(Path.Combine(Workspace,"install.txt")).Trim(), "ABB Library");
            var pickRobot = (Mechanism)await Make(station, library, Recipe.Pick);
            var gripper = await Make(station, library, Recipe.Tool);
            if (!pickRobot.AttachToFlange((IAttachableChild)gripper, true, SuctionMount()))
                throw new InvalidOperationException("Could not mount the suction gripper.");

            var product = await Make(station, library, "piece");
            foreach (var obj in Recipe.Fixtures) await Make(station, library, obj);
            Mechanism sprayRobot = null, gun = null;
            if (Recipe.Dual)
            {
                sprayRobot = (Mechanism)await Make(station, library, Recipe.Spray);
                gun = (Mechanism)await Make(station, library, Recipe.Gun);
                if (Recipe.Spacer>0)
                {
                    var adapter=new Part {Name=Recipe.Gun+"_spacer"};
                    adapter.Bodies.Add(Body.CreateSolidBox(new Matrix4(new Vector3(-.013,-.013,0)),
                        new Vector3(.026,.026,Recipe.Spacer)));
                    station.GraphicComponents.Add(adapter);
                    if (!sprayRobot.AttachToFlange((IAttachableChild)adapter,true,Matrix4.Identity))
                        throw new InvalidOperationException("Could not mount the spacer.");
                }
                if (!sprayRobot.AttachToFlange((IAttachableChild)gun, true, GunMount()))
                    throw new InvalidOperationException("Could not mount the spray gun.");
            }
            var output = Path.Combine(Workspace, "Output", DateTime.Now.ToString("yyyyMMdd-HHmmss"));
            Directory.CreateDirectory(output);
            var view = GraphicControl.ActiveGraphicControl;
            if (view != null)
            {
                view.LookAt = new Vector3(-0.7, 0.45, 0.8);
                view.LookFrom = new Vector3(3.1, -6.8, 4.8);
                view.Update();
            }
            station.SaveAs(Path.Combine(output, Recipe.Name + ".rsstn"));
            Station.UpdateGraphics();
            Log("Station saved; active=" + (station == Station.ActiveStation));

            var media = (await GandalfRobotWareManager.GetRobotWaresAsync())
                .LastOrDefault(candidate => candidate.Version.ToString().StartsWith("6.08", StringComparison.Ordinal));
            if (media == null)
                throw new InvalidOperationException("RobotWare 6.08 was not found in the RobotStudio package store.");
            if (Recipe.Dual && !Recipe.Shared) await CreateController(media, output, Recipe.Controllers[1], sprayRobot);
            station.Save();
            await CreateController(media, output, Recipe.Controllers[0], pickRobot, Recipe.Shared ? sprayRobot : null);
            station.Save();
            if (Recipe.Shared)
            {
                var shared = CheckSharedTasks(station);
                await LoadSignals(output, shared, "Shared", SignalDefinitions(false) + SignalDefinitions(true));
                CheckSharedTasks(station);
            }
            RsIrc5Controller sprayController = null;
            if (Recipe.Dual)
            {
                var sprayTcp = GunMount()*gun.GetToolDataInfo().First().ToolFrame;
                var spray = await ProgramFor(sprayRobot, sprayTcp, "Spray", Recipe.SprayEntry,
                    "tSpray", "1,[0,0,80]", Recipe.SprayTargets, Recipe.SprayProgram);
                sprayController = station.Irc5Controllers.First(c => c.Tasks.Contains(sprayRobot.Task));
                if (!Recipe.Shared) await LoadSignals(output, sprayController, "Spray", SignalDefinitions(true));
                await LoadProgram(output, sprayController, sprayRobot.Task, "Spray", Recipe.SprayEntry, spray);
            }
            var pickTcp = new Matrix4(new Vector3(0,0,Recipe.Tcp));
            var pallet = await ProgramFor(pickRobot, pickTcp, "Pallet", Recipe.PickEntry,
                "tSuction", "2,[0,0,90]", Recipe.PickTargets, Recipe.PickProgram);
            var palletController = station.Irc5Controllers.First(controller => controller.Tasks.Contains(pickRobot.Task));
            if (!Recipe.Shared) await LoadSignals(output, palletController, "Pallet", SignalDefinitions(false));
            await LoadProgram(output, palletController, pickRobot.Task, "Pallet", Recipe.PickEntry, pallet);

            AddProcess(station, product, sprayController, palletController);
            station.Save();
            var package = Path.Combine(output, Recipe.Name + ".rspag");
            var result = StationServices.PackAndGo(station, package);
            if (!result.Success)
                throw new InvalidOperationException("Pack & Go failed: " + result.Reason);
            Log("Packed " + package);
            await Observe(station, package, "first");
        }
#endif

        private static Matrix4 SuctionMount()
        {
            return Matrix4.Identity.WithEulerZYX(new Vector3(0, System.Math.PI, 0))
                .WithTranslation(new Vector3(0, 0, Recipe.Tcp));
        }

        private static Matrix4 GunMount()
        {
            return new Matrix4(new Vector3(0,0,Recipe.Spacer));
        }

        private static void CheckToolPosition(Station station, string robotName, string toolName, Matrix4 offset)
        {
            var robot = (Mechanism)station.GraphicComponents.First(item => item.Name == robotName);
            var tool = station.GraphicComponents.First(item => item.Name == toolName);
            var mount = robot.GetFlange(0).GlobalMatrix * offset;
            var expected = mount.Translation;
            var actual = tool.Transform.GlobalMatrix.Translation;
            var rotation = (mount.InverseRigid()*tool.Transform.GlobalMatrix).Quaternion;
            if (System.Math.Abs(rotation.Scalar) < System.Math.Cos(System.Math.PI/360))
                throw new InvalidOperationException(toolName+" mounting angle exceeds 1 degree");
            if (Enumerable.Range(0, 3).Any(axis => System.Math.Abs(actual[axis] - expected[axis]) > 0.005))
                throw new InvalidOperationException(toolName + " is displaced from its flange: " + actual +
                    " versus " + expected);
            Log(toolName + " mounted at " + actual);
        }

        private static async Task<Dictionary<string,string>> LogControllerStatus(Station station)
        {
            var states = new Dictionary<string,string>();
            foreach (RsIrc5Controller controller in station.Irc5Controllers)
            foreach (var task in controller.Tasks.ToArray())
            {
                var key = controller.Name + "/" + task.Name;
                try
                {
                    var connection = (RobControllerConnection)controller.ControllerConnection.RobConnection;
                    var config = Simulator.ActiveConfiguration.ControllerConfigurations[controller];
                    var execution = await connection.Rapid.GetTaskExecutionState(task.Name);
                    states[key] = execution.ToString();
                    var pointer = await connection.Rapid.GetProgramPointerPosition(task.Name);
                    var signal = ControllerSignal(task.Name == "T_ROB2", "diPart");
                    var input = await connection.IO.GetIOSignalProperties(signal);
                    Log(key + " execution=" + execution + "; pointer=" + Describe(pointer) +
                        "; " + signal + "=" + Describe(input) + "; auto=" + config.AutoStartProgram +
                        "; entry=" + config.TaskConfigurations[task].EntryPoint);
                }
                catch (Exception error)
                {
                    Log(key + " status: " + error.Message);
                }
            }
            return states;
        }

        private static string Describe(object value)
        {
            if (value == null)
                return "null";
            var type = value.GetType();
            return string.Join(",", type.GetFields().Select(field => field.Name + "=" + field.GetValue(value))
                .Concat(type.GetProperties().Where(property => property.GetIndexParameters().Length == 0)
                    .Select(property => property.Name + "=" + property.GetValue(value, null))));
        }

#if !REOPEN
        private static Task<double[]> GetJoints(Mechanism robot, Matrix4 tool, double x, double y, double z)
        {
            var world = Matrix4.Identity.WithEulerZYX(new Vector3(0, System.Math.PI, 0))
                .WithTranslation(new Vector3(x, y, z));
            var robotBase = robot.Transform.GlobalMatrix * robot.ModelBaseFrame;
            return robot.CalculateInverseKinematicsAsync(robotBase.InverseRigid() * world, tool, false);
        }

        private static async Task<string> Solve(Mechanism robot, Matrix4 tool, string name, double x, double y, double z)
        {
            var joints = await GetJoints(robot, tool, x, y, z);
            if (joints == null || joints.Length != 6)
                throw new InvalidOperationException(name + " unreachable: " + new Vector3(x, y, z));
            joints[5] = System.Math.IEEERemainder(joints[5], 2 * System.Math.PI);
            var degrees = string.Join(",", joints.Select(value => (value * 180 / System.Math.PI).ToString("F4", CultureInfo.InvariantCulture)));
            Log(name + ": " + degrees);
            return "[[" + degrees + "],[9E9,9E9,9E9,9E9,9E9,9E9]]";
        }

        private static void AddTarget(StringBuilder module, string name, string joints)
        {
            module.AppendLine("  CONST jointtarget " + name + " := " + joints + ";");
        }

        private static string SignalDefinitions(bool spray)
        {
            var prefix = spray ? "spray." : "pick.";
            var text = new StringBuilder();
            foreach (var pair in Recipe.Wires)
                for (int side=0; side<2; side++)
                    if (pair[side].StartsWith(prefix,StringComparison.Ordinal))
                    {
                        var signal = ControllerSignal(spray,pair[side].Substring(prefix.Length));
                        text.AppendFormat("      -Name \"{0}\" -SignalType \"{1}\" -Access \"All\"\r\n",signal,side==0 ? "DO" : "DI");
                    }
            return text.ToString();
        }

        private static async Task LoadSignals(string output, RsIrc5Controller controller, string prefix, string definitions)
        {
            string cfg = Path.Combine(output, prefix + "-EIO.cfg");
            File.WriteAllText(cfg, "EIO:CFG_1.0:6:1::\r\n#\r\nEIO_SIGNAL:\r\n" + definitions, Encoding.ASCII);
            var connection = (RobControllerConnection)controller.ControllerConnection.RobConnection;
            await connection.Mastership.ExecuteWithResourceAsync(RobMastershipResource.CFG,
                () => connection.Configuration.Load(cfg, RobCfgLoadMode.Add), true);
            Log(prefix + " EIO loaded");
            await controller.StartAsync(VirtualControllerRestartMode.WarmStart);
        }

        private static async Task LoadProgram(string output, RsIrc5Controller controller, RsTask task,
            string prefix, string entry, string program)
        {
            var connection = (RobControllerConnection)controller.ControllerConnection.RobConnection;
            File.WriteAllText(Path.Combine(output, prefix + "Cycle.mod"), program, Encoding.ASCII);
            await connection.Mastership.ExecuteWithResourceAsync(RobMastershipResource.RAPID, async () =>
            {
                var rapid = (RobRapid)connection.Rapid;
                var loaded = await rapid.LoadModuleText(task.Name, program, true);
                Log(prefix + " module load: " + loaded);
                var build = await rapid.Build(task.Name);
                if (build != RobRapidError.None)
                    throw new InvalidOperationException(prefix + " RAPID " + build + ": " +
                        string.Join("; ", (await rapid.GetLastBuildErrors(task.Name)).Select(error => error.ElogMsg + " at " + error.Pos)));
                await rapid.SetProgramPointerToRoutine(task.Name, entry);
            }, true);
            var config = Station.ActiveStation.SimulationConfigurations[0].ControllerConfigurations[controller];
            config.AutoStartProgram = true;
            config.AutoStopSimulation = false;
            config.TaskConfigurations[task].Active = true;
            config.TaskConfigurations[task].EntryPoint = entry;
            Log(prefix + " RAPID compiled; entry point " + entry);
        }

        private static void AddProcess(Station station, GraphicComponent product, RsIrc5Controller spray, RsIrc5Controller pallet)
        {
            product.Name = "Panel_1";
            for (var i = 2; i <= Recipe.Slots.Length; i++)
            {
                var panel = (GraphicComponent)product.Copy();
                panel.Name = "Panel_" + i;
                panel.Visible = false;
                station.GraphicComponents.Add(panel);
            }

            var process = new SmartComponent { Name = "SprayPalletProcess" };
            var asset = new Asset { Name = "CellProcess.dll", AllowSave = true };
            asset.SetData(File.ReadAllBytes(Path.Combine(Workspace, asset.Name)));
            process.Assets.Add(asset);
            station.GraphicComponents.Add(process);
            foreach (var pair in Recipe.Wires)
            {
                var input = pair[0].Contains(".");
                var parts = pair[input ? 0 : 1].Split('.');
                var paint = parts[0] == "spray";
                Link(station, process, paint ? spray : pallet, pair[input ? 1 : 0], ControllerSignal(paint, parts[1]), input);
            }
            process.IOSignals.Add(new IOSignal("CompletedCount", IOSignalType.DigitalGroupOutput));
            process.CodeBehindLocation = "SprayPallet.CellProcess, CellProcess.dll";
            process.InitializeCodeBehind();
            station.SimulationConfigurations[0].SimulatedObjects.Add(process);
        }

        private static void Link(Station station, SmartComponent process, RsIrc5Controller controller,
            string local, string remote, bool input)
        {
            process.IOSignals.Add(new IOSignal(local, input ? IOSignalType.DigitalInput : IOSignalType.DigitalOutput));
            station.Connections.Add(input
                ? new IOConnection(controller, remote, process, local)
                : new IOConnection(process, local, controller, remote));
        }

        private static async Task CreateController(RpkInfo media, string output, string name, Mechanism robot,
            Mechanism secondRobot = null)
        {
            // The first controller can unpack media after the initial lookup.
            var unpacked = (await RpkStore.GetAllAsync(media.Id))
                .FirstOrDefault(candidate => candidate.Version.ToString() == media.Version.ToString() && candidate.IsUnpacked);
            var robotWare = new RobotWareInfo(unpacked ?? media);
            var mechanism = new MechanismFacade(robot);
            var model = new SystemFromLayoutModel
            {
                RobotWareInfo = robotWare,
                SystemName = name,
                SystemParentPath = Path.Combine(output, "Controllers"),
                TaskFrameMechanism = mechanism
            };
            model.Tasks.Add(new SystemFromLayoutTask { mechanism });
            if (secondRobot != null)
            {
                var second = new MechanismFacade(secondRobot);
                model.Tasks.Add(new SystemFromLayoutTask { second });
                Log(name + " MultiMove tasks requested: " + robot.Name + ", " + secondRobot.Name);
            }
            var builder = VirtualSystemBuilderFactory.GetVirtualSystemBuilder(robotWare);
            Log("Creating " + name + " with " + robotWare + " for " + mechanism.ModelName);
            await builder.PrepareSystemAsync(model);
            Log(name + " options prepared");
            await builder.FinalizeSystemAsync(model);
            if (robot.Task == null)
                throw new InvalidOperationException(name + " did not map to " + robot.Name);
            Log(name + " mapped to " + robot.Task.Name);
        }

        private static void Place(GraphicComponent component, double x, double y, double top)
        {
            var bounds = component.GetBoundingBox(true);
            if (!bounds.IsValid())
            {
                throw new InvalidOperationException("Missing bounds for " + component.Name);
            }
            var center = bounds.Center();
            var maxZ = double.NegativeInfinity;
            foreach (var point in bounds.Corners())
                maxZ = System.Math.Max(maxZ, point[2]);
            component.Transform.Translation += new Vector3(x - center[0], y - center[1], top - maxZ);
        }

        private static void LogBounds(GraphicComponent component)
        {
            Log(component.Name + " " + component.GetType().Name + " " + component.GetBoundingBox(true));
        }

#endif
        private static void Log(string text)
        {
            File.AppendAllText(Path.Combine(Workspace, "build.log"), text + "\r\n");
        }
    }
}
