// Pin-level checks of compiler output. Time is measured in DUT clocks.
static void checkReplay() {
  Peer p("build/stream/east.bin",false);
  grid12::Program<Peer> west(p,1), east(p,7);
  grid12::Playback a{1009,3,5,2,3}, b{2033,3,5,2,1};
  auto stage = [](auto &program, grid12::Playback plan, const char *path) {
    std::ifstream in(path,std::ios::binary);
    Bytes bytes(plan.count*plan.stride);
    if (!in.read(reinterpret_cast<char*>(bytes.data()),bytes.size()) || in.peek()!=EOF)
      throw std::runtime_error("incorrect compact page count");
    program.stage(plan,bytes.data());
  };
  stage(west,a,"build/stream/west.pages");
  stage(east,b,"build/stream/east.pages");
  p.address(0x2000); p.put(1);
  west.play(a);
  auto westStart = p.time;
  auto flags = [&](unsigned site) {
    p.address(0x2010+site/2);
    return p.get() >> 4;
  };
  auto checkAt = [&](unsigned time, unsigned site, unsigned expected) {
    if (p.time > time) throw std::runtime_error("missed phase sample");
    p.tick(time-p.time);
    unsigned got = flags(site);
    if (got != expected)
      throw std::runtime_error("phase at "+std::to_string(time)+" site "+std::to_string(site)+
                               " expected "+std::to_string(expected)+" got "+std::to_string(got));
  };
  checkAt(westStart+48,1,1);
  east.play(b);
  auto eastStart = p.time;
  checkAt(westStart+350,1,3);
  checkAt(westStart+610,1,7);
  checkAt(eastStart+880,7,7);
  checkAt(eastStart+1110,7,15);
  checkAt(westStart+1900,1,7);
  checkAt(westStart+2150,1,15);
  if (west.status()!=3 || east.status()!=3)
    throw std::runtime_error("incorrect owner after loop exit");
  puts("PASS two independent compact SRAM loops, phase timing and exit tags");
}
