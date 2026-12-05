read_db /home/runner/work/protocol-emulator/protocol-emulator/src/runs/p10_final_odb/50-openroad-repairantennas/1-openroad-diodeinsertion/tt_um_protocol_emulator.odb
set block [[ord::get_db] getChip]
set block [$block getBlock]
set inst [$block findInst fanout4062]
puts "INSTANCE [$inst getName] MASTER [[$inst getMaster] getName]"
foreach it [$inst getITerms] {
  puts "ITERM [[$it getMTerm] getName] NET [[$it getNet] getName]"
}
set net [$block findNet net4062]
puts "NET [$net getName]"
foreach it [$net getITerms] {
  puts "SINK [[$it getInst] getName]/[[$it getMTerm] getName]"
}
set net [$block findNet net4064]
puts "INPUT_NET [$net getName]"
foreach it [$net getITerms] {
  puts "INPUT_PIN [[$it getInst] getName]/[[$it getMTerm] getName]"
}
