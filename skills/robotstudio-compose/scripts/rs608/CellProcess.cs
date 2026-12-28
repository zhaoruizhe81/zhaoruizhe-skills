using System;
using System.Drawing;
using System.Globalization;
using System.Linq;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio.Stations;

namespace SprayPallet
{
    public sealed class CellProcess : SmartComponentCodeBehind
    {
        private GraphicComponent[] panels;
        private Mechanism robot;
        private Matrix4 offset;
        private int pc,index;
        private double began;
        private bool carrying;
        private GraphicComponent shuttle;
        private Matrix4 origin;
        private static readonly string[] Roles={"Pick","Spray"};
        private int[] remaining;
        private int owner,next;
        private double first,resume,flow;
        private readonly string[][] program=Recipe.CellScript.Substring(5).TrimEnd('!').Split(';').Select(x=>x.Split(',')).ToArray();

        public override void OnSimulationStart(SmartComponent sc)
        {
            var objects=Station.ActiveStation.GraphicComponents;
            robot=(Mechanism)objects.First(x=>x.Name==Recipe.Pick);
            panels=Enumerable.Range(1,Recipe.Slots.Length).Select(n=>objects.First(x=>x.Name=="Panel_"+n)).ToArray();
            for (int i=0;i<panels.Length;i++)
            {
                panels[i].Color=Color.LightGray;
                panels[i].Visible=i==0;
                panels[i].Transform.GlobalMatrix=new Matrix4(Recipe.Feed);
            }
            foreach (var pair in Recipe.Wires)
                if (!pair[0].Contains(".")) sc.IOSignals[pair[0]].Value=0;
            sc.IOSignals["CompletedCount"].Value=0;
            pc=index=0;
            began=0;
            carrying=false;
            remaining=null;
            if (Recipe.Shuttle.Length!=0)
            {
                shuttle=objects.Single(x=>x.Name==Recipe.Shuttle);
                origin=shuttle.Transform.GlobalMatrix;
            }
        }

        public override double QuerySimulationStep(SmartComponent sc,double currentTime) { return 25; }

        static bool Read(SmartComponent sc,string key) { return Convert.ToBoolean(sc.IOSignals[key].Value); }

        static bool At(Vector3 actual, Vector3 point)
        {
            var d=actual-point;
            return d[0]*d[0]+d[1]*d[1]+d[2]*d[2]<=.001*.001;
        }

        bool SenseStack(SmartComponent sc, GraphicComponent panel, string output)
        {
            if (!panel.Visible || !At(panel.Transform.GlobalMatrix.Translation,Recipe.PickPoint)) return false;
            var below=Recipe.Slots[index]-new Vector3(0,0,Recipe.Objects["piece"].Size[2]);
            var stacked=panels.Take(index).Any(p=>p.Visible && At(p.Transform.GlobalMatrix.Translation,below));
            // Missing support above the deck withholds GripReady. The VC owns the bounded wait.
            if (!stacked && System.Math.Abs(below[2]-Recipe.DeckZ[index])>.000001) return false;
            sc.IOSignals[output].Value=stacked ? 1 : 0;
            return true;
        }

        static Vector3 Point(string[] row,int i)
        {
            var culture=CultureInfo.InvariantCulture;
            return new Vector3(double.Parse(row[i],culture)/1000,double.Parse(row[i+1],culture)/1000,
                double.Parse(row[i+2],culture)/1000);
        }

        // A grant survives until the VC reports the falling edge of its flow
        // pulse. Wait for both requests initially, but bound this reservation.
        bool Dispatch(SmartComponent sc,string[] row,double now)
        {
            if (remaining==null)
            {
                next=int.Parse(row[1]);
                remaining=new[]{int.Parse(row[2]),int.Parse(row[3])};
                first=flow=owner=-1;
                resume=0;
                foreach (var role in Roles) sc.IOSignals[role+"Prep"].Value=1;
                if (shuttle!=null)
                    shuttle.Transform.GlobalMatrix=origin*new Matrix4(new Vector3(index%2==0 ? Recipe.Stroke : 0,0,0));
                return false;
            }
            if (now-began>int.Parse(row[5])) throw new TimeoutException("Manifold timeout");
            if (now<resume) return false;
            for (int i=0;i<2;i++)
                if (Read(sc,Roles[i]+"Flow") && owner!=i) throw new InvalidOperationException("Unscheduled flow");
            if (owner>=0)
            {
                var role=Roles[owner];
                if (Read(sc,role+"Flow"))
                {
                    if (flow<0) flow=now;
                    return false;
                }
                if (flow<0) return false;
                if (System.Math.Abs(now-flow-int.Parse(row[4]))>75) throw new InvalidOperationException("Pulse length");
                sc.IOSignals[role+"Grant"].Value=0;
                remaining[owner]--;
                next=1-owner;
                flow=owner=-1;
                resume=now+150;
                return false;
            }
            var a=Read(sc,"PickRequest");
            var b=Read(sc,"SprayRequest");
            if (remaining[0]+remaining[1]==0)
            {
                if (a || b) return false;
                foreach (var role in Roles) sc.IOSignals[role+"Prep"].Value=0;
                remaining=null;
                return true;
            }
            a=a && remaining[0]>0;
            b=b && remaining[1]>0;
            if (!a && !b) return false;
            if (first<0) first=now;
            if (resume==0 && !(a && b) && now-first<int.Parse(row[7])) return false;
            owner=a && b ? next : a ? 0 : 1;
            sc.IOSignals[Roles[owner]+"Grant"].Value=1;
            return false;
        }

        public override void OnSimulationStep(SmartComponent sc,double currentTime,double previousTime)
        {
            if (panels==null || pc==program.Length) return;
            var panel=panels[index];
            if (Recipe.Dual && Read(sc,"SprayReady") && Read(sc,"SprayOn"))
                panel.Color=Color.FromArgb(Recipe.Colors[index]);
            var vacuum=Read(sc,"Vacuum");
            if (vacuum || carrying)
            {
                if (!Read(sc,"PickReady")) throw new InvalidOperationException("Vacuum outside handoff");
                var flange=robot.GetFlange(0).GlobalMatrix;
                if (!carrying) offset=flange.InverseRigid()*panel.Transform.GlobalMatrix;
                panel.Transform.GlobalMatrix=flange*offset;
                carrying=vacuum;
            }
            // Execute zero-duration instructions on the same simulation tick as their triggering edge.
            while (pc<program.Length)
            {
                var s=program[pc];
                var elapsed=currentTime-began;
                switch (s[0])
                {
                    case "dispatch": if (!Dispatch(sc,s,currentTime)) return; break;
                    case "sense_stack": if (!SenseStack(sc,panel,s[1])) return; break;
                    case "sense_coat":
                        if (!panel.Visible || !At(panel.Transform.GlobalMatrix.Translation,Recipe.PickPoint)) return;
                        sc.IOSignals[s[1]].Value=(panel.Color.ToArgb() & 0xffffff)==0xd3d3d3 ? 0 : 1;
                        break;
                    case "set": sc.IOSignals[s[1]].Value=int.Parse(s[2]); break;
                    case "wait":
                        if (elapsed>int.Parse(s[3])) throw new TimeoutException("Step "+pc+" waiting for "+s[1]);
                        if (Read(sc,s[1])!=(s[2]=="1")) return;
                        break;
                    case "delay": if (elapsed<int.Parse(s[1])) return; break;
                    case "convey":
                        if (carrying) throw new InvalidOperationException("Transport resource busy");
                        var ratio=System.Math.Min(1,elapsed/int.Parse(s[7]));
                        var start=Point(s,1);
                        panel.Transform.GlobalMatrix=new Matrix4(start+(Point(s,4)-start)*ratio);
                        if (ratio<1) return;
                        break;
                    case "complete":
                        if (carrying) throw new InvalidOperationException("Part still attached");
                        sc.IOSignals["CompletedCount"].Value=++index;
                        if (index<panels.Length) panels[index].Visible=true;
                        pc++; began=currentTime;
                        return;
                    default: throw new InvalidOperationException("Unknown instruction "+s[0]);
                }
                began=currentTime;
                pc++;
            }
        }
    }
}
