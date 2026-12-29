// Black-box SPI mode 3 peer. SCK runs independently of all host commands.
#include "Vtt_um_protocol_emulator.h"
#include "Stream.h"
#include "Program.h"
#include "Connections.h"
#include <cstdio>
#include <fstream>
#include <vector>
namespace spi {
#include "spi.h"
}
namespace pair_adc {
#include "pair.h"
}
namespace adc {
#include "adc.h"
}
namespace pixels {
#include "pixels.h"
}
namespace full_bank {
#include "full_bank.h"
}
namespace full_duplex {
#include "full_duplex.h"
}
namespace checked {
#include "checked.h"
}
namespace protected_tx {
#include "protected_tx.h"
}

using Bytes = std::vector<uint8_t>;
struct Peer {
  Vtt_um_protocol_emulator chip;
  Bytes input, output;
  unsigned cycles = 0, host = 0;
  bool active = false, tx, integrity = false, flash = false, paired = false;
  static constexpr unsigned half = 16;
  void tick(unsigned count) {
    while (count--) {
      unsigned bit = cycles / (2*half);
      bool high = !active || cycles % (2*half) >= half;
      unsigned miso = active && bit < input.size()*8 ?
          (input[bit/8] >> (7-bit%8)) & 1 : 0;
      // Drive opposing values so that a stale DIN selection fails every bit.
      if (paired && ((bit/8) & 1)) miso ^= 1;
      chip.uio_in = host | high | (miso<<5) | ((paired && !miso)<<6);
      chip.clk = 0;
      chip.eval();
      chip.clk = 1;
      chip.eval();
      if (!active) continue;
      if (cycles % (2*half) == half) {
        if ((chip.uio_oe & 0xe1) != ((tx ? 64 : 0) | (integrity ? 128 : 0)))
          throw std::runtime_error("incorrect GPIO direction");
        if (!(bit%8)) output.push_back(0);
        output.back() = (output.back()<<1) | ((chip.uio_out>>6)&1);
        // NOR READ 03h followed by a 24-bit address, CS held asserted.
        if (flash && bit == 31) {
          if (output[0] != 3) throw std::runtime_error("invalid flash opcode");
          unsigned addr = output[1]*65536 + output[2]*256 + output[3];
          for (unsigned i=4; i<input.size(); ++i,++addr)
            input[i] = (addr ^ (addr>>8) ^ (addr>>16)) & 255;
        }
      }
      ++cycles;
    }
  }
  void command(int op, uint8_t data) {
    chip.ui_in = data;
    host = op*4 + 2;
    tick(4);
    host -= 2;
    tick(4);
  }
  void address(unsigned addr) { command(0,addr); command(1,addr>>8); }
  void put(uint8_t data) { command(2,data); }
  uint8_t get() { command(3,0); return chip.uo_out; }
  Peer(const char *path, bool tx) : tx(tx) {
    chip.ena = 1;
    chip.rst_n = 0;
    tick(6);
    chip.rst_n = 1;
    tick(6);
    address(0x2000); put(6);
    address(0x1000);
    std::ifstream image(path,std::ios::binary);
    char byte;
    unsigned count = 0;
    while (image.get(byte)) { put(byte); ++count; }
    if (count != 896) throw std::runtime_error("bad image size");
    address(0x2000); put(0);
  }
};

void check(const char *path, grid12::Plan plan, bool tx, bool rx, bool paired = false, bool paging = false) {
  Peer p(path,tx);
  p.paired = paired;
  unsigned n = plan.first.size;
  unsigned blocks = n >= 512 ? 4 : 10;
  Bytes data(blocks*n), received(n);
  // Big-endian RGB565 color ramp and 12-bit ADC sample words.
  for (unsigned i=0; i<data.size()/2; ++i) {
    unsigned pixel = ((i%32)<<11) | ((i%64)<<5) | (31-i%32);
    data[2*i] = pixel>>8; data[2*i+1] = pixel;
    unsigned sample = (i*311+0xabc)&4095;
    p.input.push_back(sample>>8);
    p.input.push_back(sample);
  }
  if (tx && rx) {
    p.flash = true;
    data.assign(blocks*n,0xff);
    data[0]=3; data[1]=0x12; data[2]=0xff; data[3]=0xe0;
    p.input.assign(blocks*n,0xff);
  }
  grid12::Stream<Peer> stream(p,plan);
  grid12::Program<Peer> program(p,1);
  if (paging) {
    Bytes bytes(32);
    std::ifstream code("build/stream/paged_spi.pages",std::ios::binary);
    if (!code.read(reinterpret_cast<char*>(bytes.data()),bytes.size()))
      throw std::runtime_error("missing combined pages");
    program.stage(992,bytes.data(),4);
  }
  stream.start(data.data(),data.data()+n);
  if (paging) program.play(992,4);
  p.tick(60);
  if (stream.recycle(received.data(),data.data()))
    throw std::runtime_error("premature release");
  p.active = true;
  for (unsigned block=0; block<blocks; ++block) {
    unsigned boundary = (block+1)*n*8*2*Peer::half;
    p.tick(boundary-p.cycles);
    if (block+1 == blocks) p.active = false;
    if (paging && block == 0 && program.status()!=1)
      throw std::runtime_error("page reader did not finish during SPI");
    for (unsigned i=block*n; i<(block+1)*n; ++i)
      if (tx && p.output.at(i) != data[i]) {
        fprintf(stderr,"%s TX byte %u got %02x expected %02x\n",path,i,p.output[i],data[i]);
        throw std::runtime_error("TX mismatch");
      }
    bool ready = block+2 >= blocks ? stream.drain(received.data())
                                   : stream.recycle(received.data(),data.data()+(block+2)*n);
    if (!ready)
      throw std::runtime_error("missing completion");
    for (unsigned i=0; i<n; ++i)
      if (rx && received[i] != p.input[block*n+i]) {
        fprintf(stderr,"%s RX block %u byte %u got %02x expected %02x\n",
                path,block,i,received[i],p.input[block*n+i]);
        throw std::runtime_error("RX mismatch");
      }
  }
  printf("PASS %s %u continuous blocks of %u bytes\n",path,blocks,n);
}

// Independent MSB-first polynomial division. Corrupt one block only after
// both banks have completed and been recycled at least once.
void checkCRC(bool tx, unsigned corrupt) {
  Peer p(tx ? "build/stream/protected_tx.bin" : "build/stream/checked.bin",tx);
  p.integrity = true;
  auto plan = tx ? protected_tx::streamPlan : checked::streamPlan;
  grid12::Stream<Peer> stream(p,plan);
  Bytes received(8);
  for (unsigned block=0; block<6; ++block) {
    unsigned crc = 0, width = tx ? 16 : 8;
    for (unsigned i=0; i<8-width/8; ++i) {
      uint8_t value = 37*block+19*i+1;
      p.input.push_back(value);
      crc ^= unsigned(value) << (width-8);
      for (int k=0; k<8; ++k)
        crc = (crc<<1) ^ ((crc>>(width-1)) & 1 ? (tx ? 0x1021 : 7) : 0);
    }
    if (tx) p.input.push_back(crc>>8);
    p.input.push_back(crc ^ (block == corrupt));
  }
  stream.start(p.input.data(),p.input.data()+8);
  p.tick(60);
  p.active = true;
  for (unsigned block=0; block<6; ++block) {
    p.tick((block+1)*64*2*Peer::half-p.cycles);
    if (block==5) p.active = false;
    p.tick(16);
    if (bool(p.chip.uio_out & 128) != (block>=corrupt))
      throw std::runtime_error("CRC fault timing mismatch");
    bool ready = block>=4 ? stream.drain(received.data())
                          : stream.recycle(received.data(),p.input.data()+8*(block+2));
    if (!ready) throw std::runtime_error("missing checked block");
  }
}

void checkOverdue() {
  Peer p("build/stream/spi.bin",true);
  grid12::Stream<Peer> stream(p,spi::streamPlan);
  Bytes bytes(8);
  stream.start(bytes.data(),bytes.data());
  p.tick(60);
  p.active = true;
  p.tick(2*64*2*Peer::half);
  p.active = false;
  try {
    stream.recycle(bytes.data(),bytes.data());
  } catch (const std::runtime_error &) {
    return;
  }
  throw std::runtime_error("accepted an overdue refill");
}

void checkPages(unsigned site, bool automatic) {
  const std::string file = "build/stream/pages"+std::to_string(site);
  Peer p((file+".bin").c_str(),false);
  std::ifstream records(file+".pages",std::ios::binary);
  Bytes bytes(16);
  if (!records.read(reinterpret_cast<char*>(bytes.data()),16))
    throw std::runtime_error("missing pages");
  grid12::Program<Peer> program(p,site);
  const unsigned base = site%4 < 2 ? 1008 : 2032;
  auto seen = [&]() {
    p.address(0x2010+site/2);
    return (p.get() >> (4*(site%2))) & 15;
  };
  auto checkState = [&](unsigned mask, unsigned want, unsigned flags) {
    unsigned state = program.status(), actual = seen();
    if ((state & mask) != want || actual != flags)
      throw std::runtime_error("site "+std::to_string(site)+" status "+
          std::to_string(state)+" seen "+std::to_string(actual));
  };
  if (automatic) program.stage(base,bytes.data(),2);
  p.address(0x2000); p.put(1);
  p.tick(32);
  program.select();
  checkState(0x4f,9,1); // first page retired, blocked at PC2
  if (automatic) {
    p.address(0x2066); p.put((base/8)^128); p.put((base/8)^128);
    checkState(0x5f,0x49,1); // wrong island
    program.play(base,2);
    p.tick(250);
  } else {
    p.address(0x2061);
    for (int i=0;i<4;++i) p.put(bytes[i]);
    p.tick(80);
    checkState(0x4f,9,1);
    p.address(0x2063); p.put(0xff);
    checkState(0x4f,0x49,1); // skipped or replayed offset
    if (!program.refill(bytes.data())) throw std::runtime_error("host refill refused");
    p.tick(32);
    checkState(0x4f,11,3); // lower half now writable
    if (!program.refill(bytes.data()+8)) throw std::runtime_error("host refill refused");
  }
  p.tick(32);
  checkState(0xff,1,7);
  p.address(0x2000); p.put(0);
  p.address(0x2000); p.put(1);
  checkState(1,0,0); // modified boot page must be reloaded
}

void checkPrefetch() {
  Peer p("build/stream/prefetch.bin",false);
  grid12::Program<Peer> program(p,1);
  Bytes data(32);
  std::ifstream in("build/stream/prefetch.pages",std::ios::binary);
  if (!in.read(reinterpret_cast<char*>(data.data()),data.size()))
    throw std::runtime_error("missing prefetch records");
  program.stage(992,data.data(),4);
  p.address(0x2000); p.put(1);
  program.play(992,4);
  p.tick(180);
  if ((program.status() & 0x5f)!=0x15)
    throw std::runtime_error("next page was not held while the current delay executed");
  // Host payload reads remain usable while the reader waits for consumption.
  p.address(992);
  if (p.get()!=data[0]) throw std::runtime_error("host SRAM arbitration failed");
  p.tick(1400);
  if (program.status()!=1) throw std::runtime_error("unexpected final program state");
  p.address(0x2010);
  if (p.get()>>4 != 15) throw std::runtime_error("lost a phase during prefetch");
}

// A branch into the wrong row parks forever. Vary the entry row to catch
// stale or duplicated pairs, and reserve tag 3 for the final completion.
void stretch(bool automatic, bool generate) {
  const unsigned count = automatic ? 128 : 2048;
  const unsigned site = automatic ? 7 : 4;
  const std::string path = automatic ? "build/stream/bank" : "build/stream/long";
  if (generate) {
    std::ofstream out(path+".mlir");
    out << "module attributes {grid12.site = " << site << " : i64"
        << (automatic ? ", grid12.sram" : "") << "} {\n";
    unsigned rng = 1234567, entry = 0;
    for (unsigned i=0;i<=count;++i) {
      rng = 1664525u*rng + 1013904223u;
      unsigned next = rng >> 31;
      for (unsigned j=0;j<2;++j) {
        out << R"(  "grid12.row"() {op="WAIT", label="r)" << 2*i+j << '"';
        if (j!=entry) out << ", start=0:i64";
        else if (i<count) out << ", idle, yes=\"r" << 2*i+2+next << "\", tag=" << i%3 << ":i64";
        else out << ", tag=3:i64, yes=\"r" << 2*i+1-j << '"';
        out << "} : () -> ()\n";
      }
      entry = next;
    }
    out << "}\n";
    if (!out) throw std::runtime_error("cannot write stress program");
    return;
  }
  Peer p((path+".bin").c_str(),false);
  grid12::Program<Peer> program(p,site);
  Bytes data(count*8);
  std::ifstream in(path+".pages",std::ios::binary);
  if (!in.read(reinterpret_cast<char*>(data.data()),data.size()) || in.peek()!=EOF)
    throw std::runtime_error("incorrect stress program size");
  if (automatic) program.stage(1024,data.data(),count);
  p.address(0x2000); p.put(1);
  if (automatic) {
    program.play(1024,count);
    p.tick(count*150);
  } else {
    program.select();
    for (unsigned i=0;i<count;++i) {
      p.tick(1+(i*71)%193);
      if ((program.status() & 0x7f)!=(9 | ((i%2)<<1)) || !program.refill(data.data()+8*i))
        throw std::runtime_error("lost host page "+std::to_string(i));
    }
  }
  p.tick(64);
  if (program.status()!=1) throw std::runtime_error("unexpected final page owner or stall");
  p.address(0x2010+site/2);
  if (((p.get()>>(4*(site%2)))&15)!=15) throw std::runtime_error("missing terminal tag");
  printf("PASS %u %s refills (%u linked rows)\n",count,automatic?"SRAM":"host",2*(count+1));
}

int main(int argc, char **argv) {
  if (argc==2 && std::string(argv[1])=="--generate") {
    for (bool automatic : {false,true}) stretch(automatic,true);
    return 0;
  }
  // Lane 1 must yield the first mux to lane 2. Fanout uses just one tap.
  grid12::Connections cb(5,{7,8,16,42,43});
  if (cb.pins.at(7)!=6 || cb.pins.at(8)!=7 || cb.pins.at(16)!=13 ||
      cb.code!=(12u | (3u<<8) | (3u<<13)))
    throw std::runtime_error("incorrect CB matching");
  // Logic pin 2 accepts H1 only. Track 8 needs its fourth mux code.
  grid12::Connections restricted(5,{8},{{2,8}});
  if (restricted.code!=12 || restricted.pins.at(8)!=7)
    throw std::runtime_error("CB did not honor the downstream pin");
  grid12::Connections corner(1,{20,23,52,55,32});
  if (corner.gpioCode!=0xfc30 || corner.pin(1,55)!=15 || corner.pin(0,32)!=3)
    throw std::runtime_error("incorrect sparse input encoding");
  try {
    corner.pin(1,32);
    throw std::runtime_error("accepted service 0 on event 1");
  } catch (const std::invalid_argument &) {}
  for (auto bad : {std::set<int>{7,8,10}, {13,15}, {32,33,34}, {20}}) {
    try {
      grid12::Connections invalid(5,bad);
      throw std::runtime_error("accepted an impossible route");
    } catch (const std::invalid_argument &) {}
  }
  Verilated::threadContextp()->threads(1);
  for (unsigned site : {1,3,4,6,7,8,9,11})
    for (bool automatic : {false,true}) checkPages(site,automatic);
  checkPrefetch();
  for (bool automatic : {false,true}) stretch(automatic,false);
  puts("PASS host and SRAM page refill on all eight sites, stalls, abort and restart");
  check("build/stream/spi.bin",spi::streamPlan,true,true);
  check("build/stream/paged_spi.bin",spi::streamPlan,true,true,false,true);
  check("build/stream/adc.bin",adc::streamPlan,false,true);
  check("build/stream/pair.bin",pair_adc::streamPlan,false,true,true);
  check("build/stream/pixels.bin",pixels::streamPlan,true,false);
  check("build/stream/full_bank.bin",full_bank::streamPlan,false,true);
  check("build/stream/full_duplex.bin",full_duplex::streamPlan,true,true);
  for (bool tx : {false,true})
    for (unsigned corrupt : {2,3,6}) checkCRC(tx,corrupt);
  checkOverdue();
  puts("PASS CRC8 RX, CRC16 TX, west/east corruption and late host");
}
