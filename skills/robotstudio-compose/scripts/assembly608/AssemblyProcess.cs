using System;
using System.Linq;
using ABB.Robotics.RobotStudio.Stations;

namespace RSQ
{
    public sealed class AssemblyProcess : SmartComponentCodeBehind
    {
        Recipe recipe;
        Command[] frames;
        Mechanism mechanism;
        int[] order;
        IOSignal[] outputs;
        IOSignal hold, choiceInput;
        double pausedMs;
        int index;
        bool stopped;

        public override void OnSimulationStart(SmartComponent sc)
        {
            stopped = false;
            index = -1;
            pausedMs = 0;
            sc.StateCache[Contract.Index] = -1;
            sc.StateCache[Contract.Checked] = -1;
            sc.StateCache.Remove(Contract.Fault);
            sc.StateCache.Remove(Contract.ChoiceInput);
            sc.StateCache.Remove(Contract.ChoiceTick);
            sc.StateCache.Remove(Contract.ChoiceHigh);
            try
            {
                recipe = Recipe.Read(Contract.AssetData(sc, Contract.Data));
                frames = recipe.frames;
                mechanism = Station.ActiveStation.GraphicComponents.OfType<Mechanism>().Single();
                order = Contract.AxisOrder(mechanism, recipe.names);
                outputs = Contract.Outputs(sc, recipe);
                hold = Contract.Input(sc, Contract.Hold);
                choiceInput = recipe.choice == null ? null : Contract.Input(sc, recipe.choice.input);
                if (!Convert.ToBoolean(hold.Value)) Apply(sc, 0);
            }
            catch (Exception ex) { Halt(sc, ex.Message); }
        }

        public override double QuerySimulationStep(SmartComponent sc, double previousTime)
        {
            if (recipe == null || stopped) return 0;
            double step = recipe.dt * 1000;
            if (index >= 0 && index + 1 < frames.Length)
            {
                double remaining = frames[index + 1].t * 1000 - (previousTime - pausedMs);
                if (remaining > 1e-6) step = System.Math.Min(step, remaining);
            }
            return step;
        }

        public override void OnSimulationStep(SmartComponent sc, double currentTime, double previousTime)
        {
            if (stopped || recipe == null) return;
            try
            {
                // Check the outgoing frame even during holds and short simulator substeps.
                if (index >= 0)
                {
                    foreach (var output in outputs)
                    {
                        int expected = frames[index].signals[output.Name] ? 1 : 0;
                        var observed = output.Value;
                        if (observed == null || Convert.ToDouble(observed) != expected)
                        {
                            Halt(sc, "Output mismatch at frame " + index + ", signal " + output.Name +
                                ": expected=" + expected + ", actual=" + (observed ?? "null") + ", ms=" + currentTime);
                            return;
                        }
                    }
                }
                if (Convert.ToBoolean(hold.Value))
                {
                    pausedMs += currentTime - previousTime;
                    return;
                }
                if (index < 0)
                {
                    // A hold already high at startup defers the entire first frame.
                    pausedMs = currentTime;
                    Apply(sc, 0);
                    return;
                }
                bool last = index == frames.Length - 1;
                if (!last && currentTime - pausedMs + 1e-6 < frames[index + 1].t * 1000) return;

                // Sample the actual axes while this frame still owns all outputs.
                var guards = frames[index].guards;
                var actual = new double[guards.Length];
                if (guards.Length > 0)
                {
                    var q = mechanism.GetJointValues();
                    for (int i = 0; i < guards.Length; i++) actual[i] = q[order[guards[i].joint]];
                }
                sc.StateCache[Contract.Readings] = actual;
                sc.StateCache[Contract.CheckTime] = currentTime;
                sc.StateCache[Contract.Checked] = index;
                for (int i = 0; i < guards.Length; i++)
                {
                    var g = guards[i];
                    if (!(System.Math.Abs(actual[i] - g.value) <= g.tolerance))
                    {
                        Halt(sc, "Guard failed at frame " + index + ", joint " + recipe.names[g.joint] +
                            ": actual=" + actual[i] + ", target=" + g.value + ", tolerance=" + g.tolerance);
                        return;
                    }
                }
                if (last) stopped = true;
                else Apply(sc, index + 1);
            }
            catch (Exception ex) { Halt(sc, ex.Message); }
        }

        void Apply(SmartComponent sc, int next)
        {
            // Apply runs once per control frame, never for a hold or a simulator substep.
            bool sample = recipe.choice != null && next == recipe.choice.tick;
            bool high = sample && Contract.ReadBit(choiceInput);
            if (high) frames = recipe.choice.high;
            var frame = frames[next];
            if (!mechanism.SetJointValues(Contract.NativeOrder(frame.q, order), false))
                throw new InvalidOperationException("SetJointValues failed at frame " + next);
            foreach (var output in outputs) output.Value = frame.signals[output.Name] ? 1 : 0;
            index = next;
            if (sample)
            {
                sc.StateCache[Contract.ChoiceInput] = choiceInput.Name;
                sc.StateCache[Contract.ChoiceTick] = index;
                sc.StateCache[Contract.ChoiceHigh] = high;
            }
            sc.StateCache[Contract.Index] = index;
        }

        void Halt(SmartComponent sc, string reason)
        {
            stopped = true;
            sc.StateCache[Contract.Fault] = reason;
        }
    }
}
