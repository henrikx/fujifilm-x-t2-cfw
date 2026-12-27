// Post-script: decompile every function to /w/work/c/<block>.c in parallel.
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import java.util.*; import java.util.concurrent.*; import java.io.*;
public class DumpC extends GhidraScript {
  public void run() throws Exception {
    List<Function> fs = new ArrayList<>();
    for (Function f : currentProgram.getFunctionManager().getFunctions(true)) fs.add(f);
    println("functions: " + fs.size());
    int T = 4; String[] out = new String[fs.size()];
    ExecutorService ex = Executors.newFixedThreadPool(T); final java.util.concurrent.atomic.AtomicInteger k = new java.util.concurrent.atomic.AtomicInteger();
    for (int t = 0; t < T; t++) ex.submit(() -> {
      DecompInterface d = new DecompInterface(); d.openProgram(currentProgram); int i;
      while ((i = k.getAndIncrement()) < fs.size()) {
        try { DecompileResults r = d.decompileFunction(fs.get(i), 40, null);
          out[i] = r.getDecompiledFunction() != null ? r.getDecompiledFunction().getC() : "/* failed " + r.getErrorMessage() + " */\n"; }
        catch (Throwable e) { out[i] = "/* failed " + e + " */\n"; } }
      d.dispose(); });
    ex.shutdown(); ex.awaitTermination(6, TimeUnit.HOURS);
    Map<String, PrintWriter> w = new HashMap<>();
    for (int i = 0; i < out.length; i++) { Function f = fs.get(i);
      String b = currentProgram.getMemory().getBlock(f.getEntryPoint()).getName();
      PrintWriter p = w.get(b); if (p == null) w.put(b, p = new PrintWriter(new FileWriter("/w/work/c/" + b.replaceAll("[^a-z_]", "") + ".c")));
      p.println("//@ " + f.getEntryPoint() + " size " + f.getBody().getNumAddresses()); p.println(out[i]); }
    for (PrintWriter p : w.values()) p.close();
  }
}
