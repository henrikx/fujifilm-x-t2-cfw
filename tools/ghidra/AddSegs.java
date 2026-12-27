// Pre-script: add the other two segments and zero-filled RAM around the imported main segment.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.mem.*;
import java.io.FileInputStream;
public class AddSegs extends GhidraScript {
  void ram(String n, long a, long e) throws Exception {
    MemoryBlock b = currentProgram.getMemory().createUninitializedBlock(n, toAddr(a), e - a, false);
    b.setRead(true); b.setWrite(true); b.setExecute(false);
  }
  void img(String n, String f, long a) throws Exception {
    java.io.File x = new java.io.File("/w/work/" + f);
    try (FileInputStream in = new FileInputStream(x)) {
      MemoryBlock b = currentProgram.getMemory().createInitializedBlock(n, toAddr(a), in, x.length(), monitor, false);
      b.setRead(true); b.setWrite(true); b.setExecute(true);
    }
  }
  public void run() throws Exception {
    img("rec", "seg_440000.bin", 0x13d4000L);
    img("ui", "seg_820000.bin", 0x24b7000L);
    ram("ram_main", 0xb51000L + new java.io.File("/w/work/seg_230000.bin").length(), 0x13d4000L);
    ram("ram_rec", 0x1aaa000L, 0x24b7000L);
    // every push {..,lr} that follows a return or literal is a function start
    Memory m = currentProgram.getMemory(); int n = 0;
    long[][] r = {{0xb51020L, 0xdf0000L}, {0x13d4040L, 0x1900000L}, {0x24b7008L, 0x2770000L}};
    for (long[] x : r) for (long a = x[0]; a < x[1]; a += 4) {
      int w = m.getInt(toAddr(a));
      if ((w & 0xffff4000) == 0xe92d4000 || w == 0xe52db004) { disassemble(toAddr(a)); if (getFunctionAt(toAddr(a)) == null) createFunction(toAddr(a), null); n++; }
    }
    println("function seeds: " + n);
  }
}
