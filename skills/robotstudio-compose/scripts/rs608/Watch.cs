using System;
using System.Collections.Generic;
using System.Linq;
using ABB.Robotics.RobotStudio.Stations;

namespace SprayPallet
{
    internal class Watch
    {
        readonly object gate = new object();
        readonly Dictionary<string, GraphicComponent> objects;
        readonly Dictionary<string, Mechanism> robots;
        readonly Dictionary<string, List<object>> joints = new Dictionary<string, List<object>>();
        readonly Dictionary<string, double[]> last = new Dictionary<string, double[]>();
        readonly List<double> times = new List<double>();
        readonly List<object> errors = new List<object>();
        readonly List<double>[] collisions;
        readonly long[] checks, hits;
        readonly CellWatch cell;
        bool started, running;
        long ticks;
        double endMs;
        double? overflowMs;

        // PublishJson shares 32M characters with history. Bound the two streams
        // independently so even a full joint trace cannot hide a later collision.
        const int NumberChars = 26; // round-trip double plus delimiter
        int traceBudget = 10000000, eventBudget = 2000000;

        public Watch(Dictionary<string, GraphicComponent> objects, List<Mechanism> robots)
        {
            if (!Recipe.Watch) return;
            this.objects = objects;
            this.robots = robots.ToDictionary(r => r.Name);
            if (Recipe.FullCell) cell = new CellWatch(objects, robots);
            foreach (var name in this.robots.Keys) joints.Add(name, new List<object>());
            checks = new long[Recipe.Pairs.Length];
            hits = new long[checks.Length];
            collisions = new List<double>[checks.Length];
            for (int i = 0; i < checks.Length; i++) collisions[i] = new List<double>();
            eventBudget -= 1024 + 160 * checks.Length;
            if (eventBudget < 0) throw new InvalidOperationException("Watch pairs exceed JSON budget");
        }

        public void Start()
        {
            if (!Recipe.Watch) return;
            lock (gate)
            {
                if (started) throw new InvalidOperationException("Watch already started");
                started = running = true;
                Simulator.Tick += Step;
                Capture();
            }
        }

        public void Stop()
        {
            lock (gate)
            {
                if (!running) return;
                running = false;
                Simulator.Tick -= Step;
                Capture();
            }
        }

        void Step(object sender, EventArgs args)
        {
            lock (gate)
            {
                if (!running) return;
                ticks++;
                Capture();
            }
        }

        bool Reserve(ref int budget, int chars, double ms)
        {
            if (budget >= chars)
            {
                budget -= chars;
                return true;
            }
            budget = 0;
            if (!overflowMs.HasValue)
            {
                overflowMs = ms;
                errors.Add(new { ms, source = "Watch", message = "Watch JSON budget exceeded, trace incomplete" });
            }
            return false;
        }

        void Error(double ms, string source, string message)
        {
            if (message.Length > 160) message = message.Substring(0, 160);
            if (Reserve(ref eventBudget, 128 + 6 * (source.Length + message.Length), ms))
                errors.Add(new { ms, source, message });
        }

        static bool Finite(double value)
        {
            return !double.IsNaN(value) && !double.IsInfinity(value);
        }

        void Capture()
        {
            double ms;
            try
            {
                ms = Simulator.CurrentTime;
                if (!Finite(ms) || ms < 0) throw new InvalidOperationException("Invalid simulator clock");
            }
            catch (Exception ex)
            {
                ms = -1;
                Error(ms, "Simulator.CurrentTime", ex.Message);
            }

            endMs = ms;
            if (cell != null)
            {
                try { cell.Sample(ref traceBudget,ref eventBudget); }
                catch (Exception ex) { Error(ms,"CellWatch",ex.Message); }
            }
            // A repeated timestamp can still have new geometry. Always test every pair.
            for (int i = 0; i < checks.Length; i++)
            {
                var pair = Recipe.Pairs[i];
                try
                {
                    var result = CollisionDetector.CheckCollision(objects[pair[0]], objects[pair[1]], 0.0);
                    checks[i]++;
                    if (result == CollisionType.Collision)
                    {
                        // Retain the first hit and total per pair even on an invalid, over-budget run.
                        if (++hits[i] == 1 || Reserve(ref eventBudget, NumberChars, ms)) collisions[i].Add(ms);
                    }
                    else if (result != CollisionType.None) Error(ms, pair[0] + "/" + pair[1], result.ToString());
                }
                catch (Exception ex) { Error(ms, pair[0] + "/" + pair[1], ex.Message); }
            }

            if (!Reserve(ref traceBudget, NumberChars, ms)) return;
            times.Add(ms);
            foreach (var robot in robots)
            {
                object sample = null;
                try
                {
                    var q = robot.Value.GetJointValues().Select(v => v * 180 / System.Math.PI).ToArray();
                    if (q.Length != 6 || !q.All(Finite)) throw new InvalidOperationException("Invalid six-axis reading");
                    double[] previous;
                    // '=' means precisely equal to the previous six measured angles.
                    if (last.TryGetValue(robot.Key, out previous) && q.SequenceEqual(previous)) sample = "=";
                    else sample = last[robot.Key] = q;
                }
                catch (Exception ex) { Error(ms, robot.Key, ex.Message); }
                if (Reserve(ref traceBudget, sample is double[] ? 6 * NumberChars + 3 : 5, ms))
                    joints[robot.Key].Add(sample);
            }
        }

        public object Report()
        {
            if (!Recipe.Watch) return null;
            lock (gate)
            {
                if (!started) return null; // Preserve an incomplete run if preflight failed before Start.
                if (running) throw new InvalidOperationException("Watch requires Stop before Report");
                return new {
                    source = "Simulator.Tick", near_miss = 0, pairs = Recipe.Pairs, checks, hits, collisions, errors,
                    overflow_ms = overflowMs, ticks, start_ms = times[0], end_ms = endMs,
                    ms = times, joints_deg = joints, cell = cell == null ? null : cell.Report()
                };
            }
        }
    }

    // Keep the raw contacts, including mechanical mates. The independent reader
    // derives the permitted contacts from station links, signals and measured poses.
    internal sealed class CellWatch
    {
        readonly SortedDictionary<string, GraphicComponent> bodies =
            new SortedDictionary<string, GraphicComponent>(StringComparer.Ordinal);
        readonly List<string[]> pairs = new List<string[]>();
        readonly List<int[]>[] contacts;
        readonly int[] checks, hits;
        readonly GraphicComponent[] panels;
        readonly GraphicComponent grip;
        readonly SmartComponent process;
        readonly List<int> completed = new List<int>(), vacuum = new List<int>(), visible = new List<int>();
        readonly List<int> contactCounts = new List<int>();
        readonly Dictionary<string,List<object>> positions = new Dictionary<string,List<object>>();
        readonly Dictionary<string,double[]> last = new Dictionary<string,double[]>();
        readonly SweepWatch sweep;

        public CellWatch(Dictionary<string,GraphicComponent> objects, List<Mechanism> robots)
        {
            process=(SmartComponent)objects["SprayPalletProcess"];
            panels=Enumerable.Range(1,Recipe.Slots.Length).Select(i=>objects["Panel_"+i]).ToArray();
            grip=objects[Recipe.Tool];
            foreach (var panel in panels) positions.Add(panel.Name,new List<object>());
            positions.Add(grip.Name,new List<object>());
            foreach (var obj in objects.Values)
            {
                if (obj==process) continue;
                var robot=robots.SingleOrDefault(r=>r==obj);
                if (robot==null) bodies.Add(obj.Name,obj);
                else foreach (GraphicComponent link in robot.GraphicComponents) bodies.Add(robot.Name+"/"+link.Name,link);
            }
            var names=bodies.Keys.ToArray();
            if (names.Length>64) throw new InvalidOperationException("CellWatch object limit");
            for (int i=0;i<names.Length;i++)
                for (int j=i+1;j<names.Length;j++) pairs.Add(new[]{names[i],names[j]});
            checks=new int[pairs.Count];
            hits=new int[pairs.Count];
            contacts=pairs.Select(pair=>new List<int[]>()).ToArray();
            if (Recipe.Continuous) sweep=new SweepWatch(bodies,pairs.Count,process);
        }

        void Position(GraphicComponent obj,ref int budget)
        {
            var v=obj.Transform.GlobalMatrix.Translation;
            var xyz=new[]{v[0]*1000,v[1]*1000,v[2]*1000};
            double[] old;
            if (last.TryGetValue(obj.Name,out old) && xyz.SequenceEqual(old))
            {
                positions[obj.Name].Add("=");
                budget-=5;
            }
            else
            {
                positions[obj.Name].Add(last[obj.Name]=xyz);
                budget-=81;
            }
        }

        public void Sample(ref int budget,ref int eventBudget)
        {
            if (budget<40+81*(panels.Length+1) || eventBudget<40*pairs.Count)
                throw new InvalidOperationException("CellWatch JSON budget exceeded");
            int index=completed.Count;
            int n=panels.TakeWhile(p=>p.Visible).Count();
            if (panels.Skip(n).Any(p=>p.Visible)) throw new InvalidOperationException("Panel visibility gap");
            visible.Add(n);
            completed.Add(Convert.ToInt32(process.IOSignals["CompletedCount"].Value));
            vacuum.Add(Convert.ToInt32(process.IOSignals["Vacuum"].Value));
            budget-=40;
            Position(grip,ref budget);
            foreach (var panel in panels) Position(panel,ref budget);
            int total=0;
            if (sweep!=null) sweep.Begin(process);
            for (int i=0;i<pairs.Count;i++)
            {
                var pair=pairs[i];
                Part a,b;
                var result=CollisionDetector.CheckCollision(bodies[pair[0]],bodies[pair[1]],0.0,
                    DetectableUsage.Ignore,false,out a,out b);
                checks[i]++;
                if (sweep!=null) sweep.Distance(i,index,pair,result);
                if (result==CollisionType.None) continue;
                if (result!=CollisionType.Collision) throw new InvalidOperationException("Unexpected collision status: "+result);
                hits[i]++;
                total++;
                var runs=contacts[i];
                if (runs.Count>0 && runs[runs.Count-1][1]==index) runs[runs.Count-1][1]++;
                else { runs.Add(new[]{index,index+1}); eventBudget-=40; }
            }
            contactCounts.Add(total);
        }

        public object Report()
        {
            return new {source="CollisionDetector.CheckCollision",detectable="Ignore",exclude_invisible=false,
                objects=bodies.Keys.ToArray(),pairs,checks,hits,contacts,contact_counts=contactCounts,
                completed,vacuum,visible,xyz_mm=positions,sweep=sweep==null ? null : sweep.Report()};
        }
    }
}
