using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Threading.Tasks;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio.Stations;
using ABB.Robotics.RobotStudio.Stations.Forms;
using RobotStudio.Services.RobApi;
using RobotStudio.Services.RobApi.RobApi1;

namespace SprayPallet
{
    public static partial class CellBuilder
    {
#if !REOPEN
        static Task<string> Target(Mechanism robot, Matrix4 tcp, string name, Vector3 p, double? z=null)
        {
            return Solve(robot, tcp, name, p[0], p[1], z ?? p[2]);
        }

        static async Task<GraphicComponent> Make(Station station, string library, string id)
        {
            var item = Recipe.Objects[id];
            GraphicComponent obj;
            if (item.Source == "box")
            {
                var box = new Part();
                var local = id == Recipe.Tool || id == "piece" ? new Matrix4(new Vector3(-item.Size[0]/2,-item.Size[1]/2,id=="piece" ? -item.Size[2] : 0)) : Matrix4.Identity;
                box.Bodies.Add(Body.CreateSolidBox(local, item.Size));
                box.Color = System.Drawing.Color.SlateGray;
                station.GraphicComponents.Add(box);
                obj = box;
            }
            else if (item.Source.StartsWith("Assets/"))
            {
                obj = await GraphicComponent.ImportAsync(Path.Combine(Workspace, item.Source));
                station.GraphicComponents.Add(obj);
                if (id=="piece" || id==Recipe.Tool)
                {
                    var box=obj.GetBoundingBox(true);
                    if (!box.IsValid()) throw new InvalidOperationException(id+" invalid STEP bounds");
                    var center=box.Center();
                    var normal=id=="piece" ? -1 : 1;
                    for (var axis=0;axis<3;axis++)
                    {
                        double expected=axis==2 ? normal*item.Size[2]/2 : 0;
                        var span=box.Corners().Max(v=>v[axis])-box.Corners().Min(v=>v[axis]);
                        if (System.Math.Abs(span-item.Size[axis])>.0001 || System.Math.Abs(center[axis]-expected)>.0001)
                            throw new InvalidOperationException(id+" STEP size or contact origin (m) mismatched: "+box);
                    }
                }
            }
            else obj = station.GraphicComponents.AddLibraryComponent(Path.Combine(library,item.Source+".rslib"));
            obj.Name = id;
            var p = item.Position;
            if (obj is Mechanism && id != Recipe.Gun)
            {
                obj.Transform.RZ = item.Yaw;
                obj.Transform.Translation = p;
                if (p[2] > 0)
                {
                    var basePart = new Part { Name=id+"_stand" };
                    basePart.Bodies.Add(Body.CreateSolidBox(Matrix4.Identity,new Vector3(.55,.55,p[2])));
                    station.GraphicComponents.Add(basePart);
                    Place(basePart,p[0],p[1],p[2]);
                }
            }
            else if (id != Recipe.Gun)
            {
                if (item.Surface > 0)
                {
                    var hits = new List<double>();
                    for (int i=0;i<240;i++)
                    {
                        Vector3 hit; Face face;
                        if (((Part)obj).IntersectRay(new Vector3(.3 + i*.01,.2,1.25),new Vector3(0,0,-1),out hit,out face))
                            hits.Add(hit[2]);
                    }
                    if (hits.Count<120) throw new Exception(id+" no roller surface");
                    var top = obj.GetBoundingBox(true).Corners().Max(v=>v[2]);
                    var measured = hits.Max()+p[2]-top;
                    if (System.Math.Abs(measured-item.Surface)>.001) throw new Exception(id+" surface mismatch");
                    Log(id+" measured roller surface (m)="+measured);
                }
                obj.Transform.RZ = item.Yaw;
                if (id == Recipe.Tool || id == "piece")
                {
                    // Keep the local origin at the contact plane (tool) or top center (part).
                    if (id=="piece") obj.Transform.Translation = Recipe.Feed;
                }
                else Place(obj,p[0],p[1],p[2]);
            }
            LogBounds(obj);
            return obj;
        }
#endif

        // Both passes measure the actual part before it starts moving. The observer needs no CAD source file.
        static object PartBounds(Dictionary<string,GraphicComponent> objects)
        {
            if (!Recipe.Objects["piece"].Source.StartsWith("Assets/")) return null;
            var bounds=new Dictionary<string,object>();
            foreach (var item in objects.Where(s=>s.Key.StartsWith("Panel_")))
            {
                var box=item.Value.GetBoundingBox(true);
                if (!box.IsValid()) throw new InvalidOperationException(item.Key+" missing STEP geometry");
                var xyz=Position(box.Center());
                var span=Enumerable.Range(0,3).Select(i=>(box.Corners().Max(v=>v[i])-box.Corners().Min(v=>v[i]))*1000).ToArray();
                xyz[2]+=span[2]/2;
                bounds.Add(item.Key,new {size_mm=span,top_mm=xyz});
            }
            return bounds;
        }

        static double[] Position(Vector3 v) { return new[]{v[0]*1000,v[1]*1000,v[2]*1000}; }
        static object Pose(Matrix4 m)
        {
            var q=m.Quaternion;
            return new {xyz=Position(m.Translation), quat=new[]{q.Scalar,q.Vector[0],q.Vector[1],q.Vector[2]}};
        }
        static string Hash(string path)
        {
            using (var stream=File.OpenRead(path)) return Hash(stream);
        }
        static string Hash(Stream stream)
        {
            using (var sha=System.Security.Cryptography.SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
        }
        static void Mounts(Station station)
        {
            CheckToolPosition(station,Recipe.Pick,Recipe.Tool,SuctionMount());
            if (Recipe.Dual) CheckToolPosition(station,Recipe.Spray,Recipe.Gun,GunMount());
            if (Recipe.Spacer>0) CheckToolPosition(station,Recipe.Spray,Recipe.Gun+"_spacer",Matrix4.Identity);
        }

        static async Task<Dictionary<string,string>> TaskValues(Dictionary<RsIrc5Controller,string[]> taskNames, bool pointers)
        {
            var result=new Dictionary<string,string>();
            foreach (var group in taskNames)
            foreach (var task in group.Value)
            {
                var key=group.Key.Name+"/"+task;
                try
                {
                    var rapid=((RobControllerConnection)group.Key.ControllerConnection.RobConnection).Rapid;
                    if (pointers) result[key]=Describe(await rapid.GetProgramPointerPosition(task));
                    else result[key]=(await rapid.GetTaskExecutionState(task)).ToString();
                }
                catch (Exception error) { result[key]="ERROR "+error.GetBaseException().Message; }
            }
            return result;
        }

        static async Task Observe(Station station,string package,string mode)
        {
            CheckPlayback(station,package,mode);
            var objects=station.GraphicComponents.ToDictionary(x=>x.Name);
            var sc=(SmartComponent)objects["SprayPalletProcess"];
            var arm=(Mechanism)objects[Recipe.Pick];
            var gun=Recipe.Dual ? (Mechanism)objects[Recipe.Gun] : null;
            var toolFrame=Recipe.Dual ? gun.GetToolDataInfo().First().ToolFrame : Matrix4.Identity;
            var robots=new List<Mechanism> {arm};
            if (Recipe.Dual) robots.Add((Mechanism)objects[Recipe.Spray]);
            var history=new List<object>();
            var last="";
            var packageHash=Hash(package);
#if REOPEN
            if (packageHash!=Recipe.Candidate) throw new InvalidOperationException("Candidate changed before playback");
#endif
            var count=0;
            var complete=false;
            var gripReady=false;
            var coatReady=false;
            var deadline=DateTime.UtcNow.AddSeconds(Recipe.WallSeconds);
            double lastSample=-1, taskMs=-1;
            var controllers=station.Irc5Controllers.ToArray();
            var taskNames=controllers.ToDictionary(c=>c,c=>c.Tasks.Select(t=>t.Name).ToArray());
            var tasks=new Dictionary<string,string>();
            var pointers=new Dictionary<string,string>();
            Task<Dictionary<string,string>> pendingPointers=null;
            double? pointerMs=null, pendingMs=null;
            var geometry=PartBounds(objects);
            var watch=new Watch(objects,robots);
            try
            {
                Mounts(station);
                watch.Start();
                await Simulator.StartAsync();
                while (DateTime.UtcNow<deadline)
                {
                    if (station!=Station.ActiveStation) throw new InvalidOperationException("Active station changed during playback");
                    var tick=Simulator.CurrentTime;
                    if (tick<lastSample) throw new InvalidOperationException("Simulation clock moved backwards");
                    var values=sc.IOSignals.ToDictionary(x=>x.Name,x=>Convert.ToInt32(x.Value));
                    var key=string.Join(",",values.Values);
                    var refresh=last!=key || tick-taskMs>=500;
                    if (refresh || tick-lastSample>=150)
                    {
                        // Snapshot the edge before awaiting controller I/O. task_ms is the query start in simulation time.
                        var panel=objects["Panel_"+(count+1)];
                        double? queryMs=null;
                        object supports=null;
                        object inspection=null;
                        if (Recipe.CoatCheck)
                        {
                            var active=values["CoatReady"]==1;
                            if (active && !coatReady)
                                inspection=new {id=panel.Name,visible=panel.Visible,xyz=Position(panel.Transform.GlobalMatrix.Translation),
                                    rgb=panel.Color.ToArgb() & 0xffffff};
                            coatReady=active;
                        }
                        if (Recipe.GripCheck)
                        {
                            var active=values["GripReady"]==1;
                            if (active && !gripReady)
                                supports=Enumerable.Range(1,count).Select(i=>objects["Panel_"+i])
                                    .ToDictionary(p=>p.Name,p=>new {visible=p.Visible,xyz=Position(p.Transform.GlobalMatrix.Translation)});
                            gripReady=active;
                        }
                        var flange=arm.GetFlange(0).GlobalMatrix;
                        var part=Pose(panel.Transform.GlobalMatrix);
                        var tool=Pose(objects[Recipe.Tool].Transform.GlobalMatrix);
                        var gunWorld=Recipe.Dual ? gun.Transform.GlobalMatrix : Matrix4.Identity;
                        var tcp=Pose(flange*new Matrix4(new Vector3(0,0,Recipe.Tcp)));
                        var color="#"+(panel.Color.ToArgb() & 0xffffff).ToString("X6");
                        var joints=robots.ToDictionary(robot=>robot.Name,
                            robot=>robot.GetJointValues().Select(q=>q*180/System.Math.PI).ToArray());
                        // A slow pointer read must never delay the next edge or mutate a published frame.
                        if (pendingPointers!=null && pendingPointers.IsCompleted)
                        {
                            pointers=await pendingPointers;
                            pointerMs=pendingMs;
                            pendingPointers=null;
                        }
                        if (refresh)
                        {
                            taskMs=tick;
                            tasks=await TaskValues(taskNames,false);
                            if (pendingPointers==null)
                            {
                                queryMs=pendingMs=Simulator.CurrentTime;
                                pendingPointers=TaskValues(taskNames,true);
                            }
                        }
                        var taskError=tasks.Where(pair=>pair.Value.StartsWith("ERROR "))
                            .Select(pair=>pair.Key+" "+pair.Value).FirstOrDefault();
                        history.Add(new {ms=tick,id=panel.Name,signals=values,tasks,task_ms=taskMs,task_error=taskError,
                            pointers,pointer_ms=pointerMs,pointer_query_ms=queryMs,supports,inspection,
                            part,tool,tcp,color,gun=Recipe.Dual ? Pose(gunWorld) : null,
                            nozzle=Recipe.Dual ? Pose(gunWorld*toolFrame) : null,joints_deg=joints});
                        if (taskError!=null) throw new InvalidOperationException(taskError+" at "+tick+" ms");
                        lastSample=tick;
                        last=key;
                        if (history.Count>12000) throw new Exception("Trace limit exceeded");
                    }
                    if (values["CompletedCount"]!=count)
                    {
                        count=values["CompletedCount"];
                        Log("Playback count: "+count);
                        if (count==Recipe.Slots.Length) { complete=true; break; }
                    }
                    await Task.Delay(25);
                }
                if (!complete) throw new TimeoutException("Handshake timeout after "+count+" panels, signals="+last);
                if (station!=Station.ActiveStation) throw new InvalidOperationException("Active station changed during playback");
                Mounts(station);
                var view=GraphicControl.ActiveGraphicControl;
                if (view!=null)
                {
                    using (var image=view.ScreenShot(station,1600,900,ScreenshotOptions.Default,new Vector3(1,-8,-5)))
                        Publish(mode+".png",stream=>image.Save(stream,System.Drawing.Imaging.ImageFormat.Png));
                }
            }
            catch (Exception error)
            {
                complete=false;
                Log("FAILED "+error);
            }
            finally { watch.Stop(); }
            var panels=objects.Values.Where(x=>x.Name.StartsWith("Panel_")).Select(p=>new {id=p.Name,visible=p.Visible,
                pose=Pose(p.Transform.GlobalMatrix),color="#"+(p.Color.ToArgb()&0xffffff).ToString("X6")}).ToArray();
            PublishRecord(station,package,packageHash,new {mode,plan=Recipe.Hash,package=packageHash,
                run=Recipe.Run,complete,history,panels,geometry,watch=watch.Report(),controllers=controllers.Select(c=>c.Name).ToArray()},complete);
        }
    }
}
