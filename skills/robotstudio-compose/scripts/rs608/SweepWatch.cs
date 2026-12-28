using System;
using System.Collections.Generic;
using System.Linq;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio.Stations;

namespace SprayPallet
{
    // Capture raw endpoint clearances. The reader derives the displacement
    // certificate independently and never treats NearMiss as a collision.
    internal sealed class SweepWatch
    {
        const int Cap=50000; // micrometres
        readonly SortedDictionary<string,GraphicComponent> bodies;
        readonly Dictionary<string,double[][]> boxes=new Dictionary<string,double[][]>();
        readonly Dictionary<string,List<object>> poses=new Dictionary<string,List<object>>();
        readonly Dictionary<string,double[]> last=new Dictionary<string,double[]>();
        readonly HashSet<string> moved=new HashSet<string>();
        readonly Dictionary<string,List<int>> signals=new Dictionary<string,List<int>>();
        readonly List<int[]>[] gaps;
        int budget=12000000;

        public SweepWatch(SortedDictionary<string,GraphicComponent> bodies,int count,SmartComponent process)
        {
            this.bodies=bodies;
            gaps=Enumerable.Range(0,count).Select(i=>new List<int[]>()).ToArray();
            foreach (var key in bodies.Keys) poses.Add(key,new List<object>());
            foreach (IOSignal signal in process.IOSignals)
                if (signal.Name.EndsWith("Prep") || signal.Name.EndsWith("Grant") ||
                    signal.Name.EndsWith("Flow") || signal.Name.EndsWith("Request"))
                    signals.Add(signal.Name,new List<int>());
        }

        public void Begin(SmartComponent process)
        {
            if (budget<250*bodies.Count+32*gaps.Length) throw new InvalidOperationException("Sweep trace budget exceeded");
            moved.Clear();
            foreach (var item in bodies)
            {
                var key=item.Key;
                var matrix=item.Value.Transform.GlobalMatrix;
                var p=matrix.Translation;
                var q=matrix.Quaternion;
                var row=new[]{p[0]*1000,p[1]*1000,p[2]*1000,q.Scalar,q.Vector[0],q.Vector[1],q.Vector[2]};
                double[] old;
                if (last.TryGetValue(key,out old) && row.SequenceEqual(old))
                {
                    poses[key].Add("=");
                    budget-=5;
                    continue;
                }
                if (old==null)
                {
                    var box=item.Value.GetBoundingBox(true);
                    if (!box.IsValid()) throw new InvalidOperationException("Missing swept bounds "+key);
                    var corners=box.Corners();
                    boxes[key]=new[]{Enumerable.Range(0,3).Select(i=>corners.Min(c=>c[i])*1000).ToArray(),
                                     Enumerable.Range(0,3).Select(i=>corners.Max(c=>c[i])*1000).ToArray()};
                }
                moved.Add(key);
                poses[key].Add(last[key]=row);
                budget-=190;
            }
            foreach (var s in signals) s.Value.Add(Convert.ToInt32(process.IOSignals[s.Key].Value));
            budget-=signals.Count*3;
        }

        public void Distance(int i,int index,string[] pair,CollisionType contact)
        {
            var runs=gaps[i];
            var previous=runs.Count==0 ? -2 : runs[runs.Count-1][1];
            int gap=-1;
            if (contact==CollisionType.None)
            {
                if (previous>=0 && !moved.Contains(pair[0]) && !moved.Contains(pair[1])) return;
                Part one,two;
                var a=bodies[pair[0]];
                var b=bodies[pair[1]];
                var result=CollisionDetector.CheckCollision(a,b,Cap/1e6,DetectableUsage.Ignore,false,out one,out two);
                if (result==CollisionType.None) gap=Cap;
                else if (CollisionDetector.CheckCollision(a,b,.015,DetectableUsage.Ignore,false,out one,out two)==CollisionType.None)
                    gap=15000;
                else
                {
                    Vector3 x,y;
                    var d=CollisionDetector.MinimumDistance(a,b,out x,out y,out one,out two,DetectableUsage.Ignore);
                    if (d<0 || double.IsInfinity(d) || double.IsNaN(d)) throw new InvalidOperationException("Invalid clearance "+string.Join("/",pair));
                    gap=(int)System.Math.Floor(System.Math.Min(d*1e6,Cap));
                }
            }
            if (previous!=gap)
            {
                runs.Add(new[]{index,gap});
                budget-=32;
            }
        }

        public object Report()
        {
            return new {source="CollisionDetector.CheckCollision+MinimumDistance",cap_um=Cap,
                initial_aabb_mm=boxes,poses,gaps_um=gaps,signals};
        }
    }
}
