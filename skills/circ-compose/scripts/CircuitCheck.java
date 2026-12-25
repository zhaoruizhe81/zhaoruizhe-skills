import com.cburch.logisim.Main;
import com.cburch.logisim.circuit.Circuit;
import com.cburch.logisim.circuit.CircuitAttributes;
import com.cburch.logisim.circuit.CircuitState;
import com.cburch.logisim.circuit.SubcircuitFactory;
import com.cburch.logisim.comp.Component;
import com.cburch.logisim.comp.EndData;
import com.cburch.logisim.data.Location;
import com.cburch.logisim.data.Value;
import com.cburch.logisim.file.Loader;
import com.cburch.logisim.file.LogisimFile;
import com.cburch.logisim.instance.StdAttr;
import com.cburch.logisim.proj.Project;
import com.cburch.logisim.std.wiring.Pin;
import com.cburch.logisim.std.wiring.Tunnel;
import java.io.*;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

public class CircuitCheck {
    private static LogisimFile open(File path) throws Exception {
        var loader = new Loader(null) {
            @Override public void showError(String message) {
                throw new IllegalStateException(path + ": " + message);
            }
        };
        var file = loader.openLogisimFile(path);
        if (file.getMainCircuit() == null) throw new IOException("Missing main circuit in " + path);
        for (var circuit : file.getCircuits()) {
            var conflicts = circuit.getWidthIncompatibilityData();
            if (conflicts == null) continue;
            for (var conflict : conflicts) {
                var detail = new StringBuilder("Width mismatch in ").append(circuit.getName());
                for (int i = 0; i < conflict.size(); i++) {
                    detail.append(' ').append(conflict.getPoint(i)).append('=').append(conflict.getBitWidth(i));
                }
                throw new IOException(detail.toString());
            }
        }
        return file;
    }

    private static String label(Component component) {
        var attrs = component.getAttributeSet();
        return attrs.containsAttribute(StdAttr.LABEL) ? attrs.getValue(StdAttr.LABEL) : "";
    }

    private record Probe(CircuitState state, Location point) {
        Value read() { return state.getValue(point); }
    }

    private static String coordinate(Location loc) {
        return "(" + loc.getX() + "," + loc.getY() + ")";
    }

    private static Component select(Circuit circuit, String key, String path) throws IOException {
        if (key.isBlank()) throw new IOException("Empty probe path segment: " + path);
        Component match = null;
        for (var component : circuit.getNonWires()) {
            if (!coordinate(component.getLocation()).equals(key) && !key.equals(label(component))) continue;
            if (match != null) {
                // Same-label tunnels are multiple access points to a single net.
                if (match.getFactory() instanceof Tunnel && component.getFactory() instanceof Tunnel
                        && key.equals(label(match)) && key.equals(label(component))) continue;
                throw new IOException("Ambiguous probe segment " + key + " in " + path);
            }
            match = component;
        }
        if (match == null) throw new IOException("Unknown probe segment " + key + " in " + path);
        return match;
    }

    private static Probe resolve(CircuitState state, String path) throws IOException {
        String[] parts = path.split("/", -1);
        int last = parts.length - 1;
        for (int i = 0; i < last; i++) {
            var match = select(state.getCircuit(), parts[i], path);
            if (!(match.getFactory() instanceof SubcircuitFactory child)) {
                throw new IOException("Expected subcircuit instance " + parts[i] + " in " + path);
            }
            state = child.getSubstate(state, match);
        }
        String key = parts[last];
        if (key.startsWith("@(")) {
            for (var component : state.getCircuit().getNonWires()) {
                for (var end : component.getEnds()) {
                    var loc = end.getLocation();
                    if (key.equals("@" + coordinate(loc))) return new Probe(state, loc);
                }
            }
            throw new IOException("Unknown probe endpoint: " + path);
        }
        int port = 0;
        int suffix = key.lastIndexOf(":p");
        if (suffix >= 0) {
            String index = key.substring(suffix + 2);
            if (!index.matches("[0-9]{1,9}")) throw new IOException("Invalid probe port: " + path);
            port = Integer.parseInt(index);
            key = key.substring(0, suffix);
        }
        var match = select(state.getCircuit(), key, path);
        if (port >= match.getEnds().size()) throw new IOException("Invalid probe port: " + path);
        return new Probe(state, match.getEnd(port).getLocation());
    }

    private record Driver(Probe enable, String path) {}

    // Logisim 3.9.0 keeps its resolved per-bit WireThreads package-private. The same
    // thread identifies connected bits even across tunnels and remapped splitters.
    private static final class NativeNets {
        private final Field wires, threads;
        private final Method bundleAt;
        private final Set<Set<Driver>> shared = new LinkedHashSet<>();

        NativeNets(CircuitState root) throws ReflectiveOperationException {
            wires = Circuit.class.getDeclaredField("wires");
            bundleAt = wires.getType().getDeclaredMethod("getWireBundle", Location.class);
            threads = bundleAt.getReturnType().getDeclaredField("threads");
            wires.setAccessible(true);
            bundleAt.setAccessible(true);
            threads.setAccessible(true);
            collect(root, root.getCircuit().getName());
        }

        private record Contact(Location point, int bit) {}

        private Object[] bits(Circuit circuit, EndData port) throws ReflectiveOperationException {
            var point = port.getLocation();
            var bundle = bundleAt.invoke(wires.get(circuit), point);
            if (bundle != null && threads.get(bundle) instanceof Object[] bits) return bits;
            // Directly touching component ends can have no wire bundle.
            var contacts = new Contact[port.getWidth().getWidth()];
            for (int i = 0; i < contacts.length; i++) contacts[i] = new Contact(point, i);
            return contacts;
        }

        private Map<Object, Set<Driver>> collect(CircuitState state, String path) throws ReflectiveOperationException {
            var circuit = state.getCircuit();
            // Instances share a circuit definition and its threads, but not their drivers.
            var nets = new LinkedHashMap<Object, Set<Driver>>();
            for (var component : circuit.getNonWires()) {
                var factory = component.getFactory();
                String name = factory.getName();
                String site = path + "/" + label(component) + "@" + component.getLocation();
                if (factory instanceof SubcircuitFactory child) {
                    var nested = collect(child.getSubstate(state, component), site);
                    if (nested.isEmpty()) continue;
                    var pins = ((CircuitAttributes) component.getAttributeSet()).getPinInstances();
                    for (int p = 0; p < pins.length; p++) {
                        if (Pin.FACTORY.isInputPin(pins[p])) continue;
                        var inner = bits(child.getSubcircuit(), pins[p].getComponent().getEnd(0));
                        var outer = bits(circuit, component.getEnd(p));
                        for (int b = 0; b < inner.length; b++) {
                            var drivers = nested.get(inner[b]);
                            if (drivers != null) nets.computeIfAbsent(outer[b], k -> new LinkedHashSet<>()).addAll(drivers);
                        }
                    }
                } else if (name.equals("Controlled Buffer") || name.equals("Controlled Inverter")) {
                    var enable = new Probe(state, component.getEnd(2).getLocation());
                    var driver = new Driver(enable, site + " " + name);
                    for (var bit : bits(circuit, component.getEnd(0))) {
                        nets.computeIfAbsent(bit, k -> new LinkedHashSet<>()).add(driver);
                    }
                }
            }
            for (var drivers : nets.values()) if (drivers.size() > 1) shared.add(drivers);
            return nets;
        }

        void check(int row) throws IOException {
            for (var drivers : shared) {
                Driver active = null;
                for (var driver : drivers) {
                    if (!Value.TRUE.equals(driver.enable.read())) continue;
                    if (active != null) throw new IOException("Row " + row + ": tri-state conflict between "
                            + active.path + " and " + driver.path);
                    active = driver;
                }
            }
        }
    }

    private static String format(Value value) {
        return value.isFullyDefined() ? Long.toUnsignedString(value.toLongValue()) : value.toBinaryString();
    }

    private static void simulate(LogisimFile file, PrintStream results, String name, List<String> paths)
            throws IOException, ReflectiveOperationException {
        var circuit = name.isEmpty() ? file.getMainCircuit() : file.getCircuit(name);
        if (circuit == null) throw new IOException("Unknown circuit: " + name);
        var rows = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String line = rows.readLine();
        if (line == null && paths.isEmpty()) return;

        var state = new CircuitState(new Project(file), circuit);
        var propagator = state.getPropagator();
        var probes = new ArrayList<Probe>();
        for (String path : paths) probes.add(resolve(state, path));
        var nets = new NativeNets(state);
        var inputs = new HashMap<String, Component>();
        var outputs = new TreeMap<String, Component>();
        for (var component : circuit.getNonWires()) {
            if (!(component.getFactory() instanceof Pin pin)) continue;
            String pinName = label(component);
            if (pinName.isBlank() || inputs.containsKey(pinName) || outputs.containsKey(pinName)) {
                throw new IOException("Missing or duplicate pin label at " + component.getLocation());
            }
            var ports = pin.isInputPin(state.getInstanceState(component).getInstance()) ? inputs : outputs;
            ports.put(pinName, component);
        }

        for (int row = 1; line != null; row++, line = rows.readLine()) {
            var missing = new TreeSet<>(inputs.keySet());
            for (String field : line.split("\t", -1)) {
                String[] pair = field.split("=", 2);
                if (pair.length != 2 || !missing.remove(pair[0])) {
                    throw new IOException("Row " + row + ": invalid or duplicate input " + field);
                }
                var input = state.getInstanceState(inputs.get(pair[0]));
                int width = Pin.FACTORY.getWidth(input.getInstance()).getWidth();
                long value = Long.parseUnsignedLong(pair[1]);
                if (width < 64 && (value >>> width) != 0) {
                    throw new IOException("Row " + row + ": out of range " + field);
                }
                Pin.FACTORY.setValue(input, Value.createKnown(width, value));
            }
            if (!missing.isEmpty()) throw new IOException("Row " + row + ": missing inputs " + missing);

            // Pin.setValue only changes the intended value. Schedule the whole phase together.
            state.markComponentsDirty(inputs.values());
            propagator.propagate();
            if (propagator.isOscillating()) throw new IOException("Oscillation at row " + row);
            nets.check(row);
            var result = new StringBuilder("RESULT");
            outputs.forEach((pinName, component) -> {
                var value = Pin.FACTORY.getValue(state.getInstanceState(component));
                result.append('\t').append(pinName).append('=').append(format(value));
            });
            for (int i = 0; i < probes.size(); i++) {
                result.append("\t@").append(i).append('=').append(format(probes.get(i).read()));
            }
            results.println(result);
        }
    }

    public static void main(String[] args) {
        var results = System.out;
        System.setOut(System.err);
        try {
            Main.headless = true;
            if (args.length < 2 || args.length > 4) {
                throw new IllegalArgumentException("Expected INPUT.circ NORMALIZED.circ [circuitName] [probeFile]");
            }
            var source = new File(args[0]).getAbsoluteFile();
            var copy = new File(args[1]).getAbsoluteFile();
            String name = args.length >= 3 ? args[2] : "";
            List<String> paths = args.length == 4 ? Files.readAllLines(Path.of(args[3])) : List.of();
            if (copy.exists() && Files.isSameFile(source.toPath(), copy.toPath())) {
                throw new IOException("Normalized copy must differ from input");
            }
            var original = open(source);
            if (!original.getLoader().save(original, copy)) throw new IOException("Save failed: " + copy);
            simulate(open(copy), results, name, paths);
        } catch (Throwable failure) {
            failure.printStackTrace(System.err);
            System.exit(1);
        }
        System.exit(0);
    }
}
