using System;
using System.Globalization;
using System.Text;
using System.Threading.Tasks;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio.Stations;

namespace SprayPallet
{
    public static partial class CellBuilder
    {
        static string Seconds(string ms)
        {
            return (int.Parse(ms,CultureInfo.InvariantCulture)/1000.0).ToString("0.###",CultureInfo.InvariantCulture);
        }

        static async Task<string> ProgramFor(Mechanism robot, Matrix4 tcp, string prefix, string entry,
            string tool, string load, Vector3[] targets, string[][] instructions)
        {
            var text=new StringBuilder("MODULE "+prefix+"Cycle\n");
            var q=tcp.Quaternion;
            text.AppendFormat(CultureInfo.InvariantCulture,
                "  PERS tooldata {7} := [TRUE,[[{0:F4},{1:F4},{2:F4}],[{3:F8},{4:F8},{5:F8},{6:F8}]],[{8},[1,0,0,0],0,0,0]];\n",
                tcp.Translation[0]*1000,tcp.Translation[1]*1000,tcp.Translation[2]*1000,
                q.Scalar,q.Vector[0],q.Vector[1],q.Vector[2],tool,load);
            for (int i=0;i<targets.Length;i++)
            {
                var name="j"+(i+1);
                AddTarget(text,name,await Target(robot,tcp,prefix+"."+name,targets[i]));
            }
            text.AppendLine("  PROC "+entry+"()");
            var spray=robot.Name==Recipe.Spray;
            foreach (var s in instructions)
            {
                string line;
                switch (s[0])
                {
                    case "joint": line="MoveAbsJ "+s[1]+",v"+s[2]+",fine,"+tool; break;
                    case "linear": line="MoveL CalcRobT("+s[1]+","+tool+"),v"+s[2]+",fine,"+tool; break;
                    case "set": line="SetDO "+ControllerSignal(spray,s[1])+","+s[2]; break;
                    case "wait": line="WaitDI "+ControllerSignal(spray,s[1])+","+s[2]+(s.Length==4 ? "\\MaxTime:="+Seconds(s[3]) : ""); break;
                    case "grip_branch":
                    case "coat_branch":
                        text.AppendLine("    IF "+s[1]+" = 1 THEN");
                        Hold(text,s[2],s[3]);
                        text.AppendLine("    ELSE");
                        Hold(text,s[4],s[5]);
                        text.AppendLine("    ENDIF");
                        continue;
                    case "delay": line="WaitTime "+Seconds(s[1]); break;
                    default: throw new InvalidOperationException("Unknown action "+s[0]);
                }
                text.AppendLine("    "+line+";");
            }
            return text.AppendLine("  ENDPROC\nENDMODULE").ToString();
        }

        static void Hold(StringBuilder text, string output, string ms)
        {
            text.AppendLine("      SetDO "+output+",1;");
            text.AppendLine("      WaitTime "+Seconds(ms)+";");
            text.AppendLine("      SetDO "+output+",0;");
        }
    }
}
