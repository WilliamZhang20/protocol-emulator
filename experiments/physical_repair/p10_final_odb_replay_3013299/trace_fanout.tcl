read_db /home/runner/work/protocol-emulator/protocol-emulator/src/runs/p10_final_odb/50-openroad-repairantennas/1-openroad-diodeinsertion/tt_um_protocol_emulator.odb
set block [[ord::get_db] getChip]
set block [$block getBlock]
set net [$block findNet net4064]
for {set depth 0} {$depth < 12} {incr depth} {
  puts "DEPTH $depth NET [$net getName]"
  set found 0
  foreach it [$net getITerms] {
    set mt [$it getMTerm]
    if {[$mt getIoType] eq "OUTPUT"} {
      set inst [$it getInst]
      puts "DRIVER [$inst getName] [[$inst getMaster] getName]/[$mt getName]"
      set found 1
      foreach pin [$inst getITerms] {
        set pmt [$pin getMTerm]
        if {[$pmt getIoType] eq "INPUT"} {
          puts " INPUT [[$pin getNet] getName]"
          set net [$pin getNet]
          break
        }
      }
      break
    }
  }
  if {!$found} {puts "NO_CELL_DRIVER"; break}
  if {[[$inst getMaster] getName] ni {sg13cmos5l_buf_1 sg13cmos5l_buf_2 sg13cmos5l_buf_4 sg13cmos5l_buf_8}} {break}
}
