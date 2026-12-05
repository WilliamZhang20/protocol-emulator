| function | rate | tightest loop | link-speed (L=600 ns) | MCU C (L=2 us) | MicroPython (L=200 us) | chip evidence |
|---|---|---|---|---|---|---|
| UART RX | 9.6 kBd | sample each bit (mid-bit, from the start edge): 31.3 us | HOST | HOST | CHIP | uart, uart_trio, uart_pair_* @ 4 clk/bit in the serial family |
| UART RX | 115 kBd | sample each bit (mid-bit, from the start edge): 2.6 us | HOST | HOST | CHIP | uart, uart_trio, uart_pair_* @ 4 clk/bit in the serial family |
| UART RX | 1 MBd | sample each bit (mid-bit, from the start edge): 300 ns | CHIP | CHIP | CHIP | uart, uart_trio, uart_pair_* @ 4 clk/bit in the serial family |
| UART RX | 3 MBd | sample each bit (mid-bit, from the start edge): 100 ns | CHIP | CHIP | CHIP | uart, uart_trio, uart_pair_* @ 4 clk/bit in the serial family |
| UART TX | 9.6 kBd | place each edge (frame error budget): 5.21 us | HOST | HOST | CHIP | uart, uart_trio, uart_pair_* @ 4 clk/bit in the serial family |
| UART TX | 115 kBd | place each edge (frame error budget): 434 ns | CHIP | CHIP | CHIP | uart, uart_trio, uart_pair_* @ 4 clk/bit in the serial family |
| UART TX | 1 MBd | place each edge (frame error budget): 50 ns | CHIP | CHIP | CHIP | uart, uart_trio, uart_pair_* @ 4 clk/bit in the serial family |
| UART TX | 3 MBd | place each edge (frame error budget): 16.7 ns | CLOCK | CLOCK | CLOCK | uart, uart_trio, uart_pair_* @ 4 clk/bit in the serial family |
| MIDI in/out | 31.25 kBd | edge: 1.6 us | HOST | CHIP~ | CHIP~ | like uart, uart_trio, uart_pair_*: UART at 31.25 kBd |
| DMX512 TX | 250 kBd | edge: 200 ns | CHIP~ | CHIP~ | CHIP~ | like uart, uart_trio, uart_pair_*: UART + a timed break |
| Modbus RTU frame end | 19.2 kBd | sample: 15.6 us | HOST | HOST | CHIP~ | like uart, uart_trio, uart_pair_*: UART; silence timeout on a timer or the host |
| LIN responder | 19.2 kb/s | sample: 15.6 us | HOST | HOST | CHIP~ | like uart, uart_trio, uart_pair_*: UART + break detect; crystal clock, so no sync-field baud trim |
| SPI controller | 1 MHz | drive SCK/MOSI, sample MISO: 500 ns (pausable) | CHIP * | CHIP * | CHIP * | spi, spi_family @ half >= 4 clk (mode 0; mode 3: 6) |
| SPI controller | 4 MHz | drive SCK/MOSI, sample MISO: 125 ns (pausable) | CHIP * | CHIP * | CHIP * | spi, spi_family @ half >= 4 clk (mode 0; mode 3: 6) |
| SPI controller | 6.25 MHz | drive SCK/MOSI, sample MISO: 80 ns (pausable) | CHIP * | CHIP * | CHIP * | spi, spi_family @ half >= 4 clk (mode 0; mode 3: 6) |
| SPI controller | 10 MHz | drive SCK/MOSI, sample MISO: 50 ns (pausable) | CLOCK * | CLOCK * | CLOCK * | spi, spi_family @ half >= 4 clk (mode 0; mode 3: 6) |
| SPI controller | 25 MHz | drive SCK/MOSI, sample MISO: 20 ns (pausable) | CLOCK * | CLOCK * | CLOCK * | spi, spi_family @ half >= 4 clk (mode 0; mode 3: 6) |
| JTAG controller | 1 MHz | TCK half period: 500 ns (pausable) | CHIP * | CHIP * | CHIP * | jtag @ 1.56 MHz TCK |
| JTAG controller | 6.25 MHz | TCK half period: 80 ns (pausable) | CHIP~ * | CHIP~ * | CHIP~ * | jtag @ 1.56 MHz TCK |
| JTAG controller | 10 MHz | TCK half period: 50 ns (pausable) | CLOCK * | CLOCK * | CLOCK * | jtag @ 1.56 MHz TCK |
| SWD controller | 1 MHz | SWCLK half period, turnaround: 500 ns (pausable) | CHIP * | CHIP * | CHIP * | swd @ 1.56 MHz SWCLK |
| SWD controller | 6.25 MHz | SWCLK half period, turnaround: 80 ns (pausable) | CHIP~ * | CHIP~ * | CHIP~ * | swd @ 1.56 MHz SWCLK |
| SWD controller | 10 MHz | SWCLK half period, turnaround: 50 ns (pausable) | CLOCK * | CLOCK * | CLOCK * | swd @ 1.56 MHz SWCLK |
| MDIO controller | 2.5 MHz | MDC half period, turnaround: 200 ns (pausable) | CHIP~ * | CHIP~ * | CHIP~ * | like swd: SWD-like: clock out, bidirectional data with turnaround |
| SD host, 1-bit | 400 kHz init | CLK half period (clock may stop): 1.25 us (pausable) | HOST | CHIP? * | CHIP? * | CRC7/CRC16 can be on the host (not time-critical when the clock may stop) |
| SD host, 1-bit | 6.25 MHz | CLK half period (clock may stop): 80 ns (pausable) | CHIP? * | CHIP? * | CHIP? * | CRC7/CRC16 can be on the host (not time-critical when the clock may stop) |
| SD host, 1-bit | 25 MHz | CLK half period (clock may stop): 20 ns (pausable) | CLOCK * | CLOCK * | CLOCK * | CRC7/CRC16 can be on the host (not time-critical when the clock may stop) |
| SD host, 4-bit | 6.25 MHz | CLK half period: 80 ns (pausable) | PINS (5b/0i/1o) * | PINS (5b/0i/1o) * | PINS (5b/0i/1o) * | four DAT shifters; 3 of 4 captured on the window RTL |
| SD host, 4-bit | 25 MHz | CLK half period: 20 ns (pausable) | CLOCK * | CLOCK * | CLOCK * | four DAT shifters; 3 of 4 captured on the window RTL |
| SD host, 4-bit read only | 6.25 MHz | CLK half period: 80 ns (pausable) | R1 (1b/4i/1o) * | R1 (1b/4i/1o) * | R1 (1b/4i/1o) * | four DAT shifters |
| SD host, 4-bit read only | 25 MHz | CLK half period: 20 ns (pausable) | CLOCK * | CLOCK * | CLOCK * | four DAT shifters |
| QSPI flash controller | 6.25 MHz | SCK half period: 80 ns (pausable) | PINS (4b/0i/1o) * | PINS (4b/0i/1o) * | PINS (4b/0i/1o) * | four shifters on one clock |
| QSPI flash controller | 25 MHz | SCK half period: 20 ns (pausable) | CLOCK * | CLOCK * | CLOCK * | four shifters on one clock |
| I2C controller | 100 kHz | own SCL timing (tHIGH): 4 us (pausable) | HOST | HOST | CHIP * | i2c_uart_tx @ 100 kHz |
| I2C controller | 400 kHz | own SCL timing (tHIGH): 600 ns (pausable) | HOST | CHIP~ * | CHIP~ * | i2c_uart_tx @ 100 kHz |
| I2C controller | 1 MHz | own SCL timing (tHIGH): 260 ns (pausable) | CHIP~ * | CHIP~ * | CHIP~ * | i2c_uart_tx @ 100 kHz |
| SMBus controller | 100 kHz | own SCL timing: 4 us (pausable) | HOST | HOST | CHIP~ | like i2c_uart_tx: I2C controller; pauses only with SCL low |
| 1-Wire controller | standard | read slot: sample before 15 us (2 us OD): 4 us (pausable) | HOST | HOST | CHIP? * | timer + pad + sample: the UART primitives |
| 1-Wire controller | overdrive | read slot: sample before 15 us (2 us OD): 500 ns (pausable) | CHIP? * | CHIP? * | CHIP? * | timer + pad + sample: the UART primitives |
| I2S controller TX | 48 kHz x 32 | BCLK half period, continuous (no pause): 326 ns | CHIP~ | CHIP~ | CHIP~ | like spi, spi_family: SPI-like controller on a continuous stream |
| WS2812 TX | 800 kHz | T0H/T1H +-150 ns, no gap > ~5 us in a frame: 150 ns | CHIP? | CHIP? | CHIP? | pulse-width code per bit: shifter bit selects a timer width |
| IR NEC TX (38 kHz carrier) | 38 kHz | carrier edges: 1.32 us | HOST | CHIP? | CHIP? | timer carrier gated by a second timer |
| PS/2 device (keyboard) | 10-16.7 kHz | own clock, >= 10 kHz (no slower): 40 us | HOST | HOST | CHIP | ps2 @ ~12 kHz |
| SPI target | 1 MHz | SCK edge -> MISO valid by the next edge: 500 ns | CHIP | CHIP | CHIP | spi_target @ 2.5 MHz SCK |
| SPI target | 4 MHz | SCK edge -> MISO valid by the next edge: 125 ns | CHIP~ | CHIP~ | CHIP~ | spi_target @ 2.5 MHz SCK |
| SPI target | 6.25 MHz | SCK edge -> MISO valid by the next edge: 80 ns | CLOCK | CLOCK | CLOCK | spi_target @ 2.5 MHz SCK |
| SPI target | 10 MHz | SCK edge -> MISO valid by the next edge: 50 ns | CLOCK | CLOCK | CLOCK | spi_target @ 2.5 MHz SCK |
| SPI target | 25 MHz | SCK edge -> MISO valid by the next edge: 20 ns | CLOCK | CLOCK | CLOCK | spi_target @ 2.5 MHz SCK |
| I2C target | 100 kHz | SCL fall -> SDA valid (tVD;DAT), ACK decision: 3.45 us | HOST | HOST | CHIP | i2c_target, i2c_target_rw @ 625 kHz SCL |
| I2C target | 400 kHz | START: SDA fall with SCL high: 600 ns | HOST | CHIP | CHIP | i2c_target, i2c_target_rw @ 625 kHz SCL |
| I2C target | 1 MHz | START: SDA fall with SCL high: 260 ns | CHIP~ | CHIP~ | CHIP~ | i2c_target, i2c_target_rw @ 625 kHz SCL |
| I2C target, stretching | 100 kHz | reflex: SCL fall -> hold SCL low (tLOW): 4.7 us | HOST | HOST | CHIP? | the one tight loop is a reflex; every decision then waits for the host |
| I2C target, stretching | 400 kHz | reflex: SCL fall -> hold SCL low (tLOW): 1.3 us | HOST | CHIP? | CHIP? | the one tight loop is a reflex; every decision then waits for the host |
| I2C target, stretching | 1 MHz | reflex: SCL fall -> hold SCL low (tLOW): 500 ns | CHIP? | CHIP? | CHIP? | the one tight loop is a reflex; every decision then waits for the host |
| PS/2 host (reads a keyboard) | 10-16.7 kHz | sample DATA on CLK fall: 15 us | HOST | HOST | CHIP | ps2_host @ 12.5-16.7 kHz |
| JTAG target (TAP) | 1 MHz | TCK fall -> TDO valid: 500 ns | CHIP~ | CHIP~ | CHIP~ | like spi_target: SPI-target-like, TMS state machine in a logic cell |
| JTAG target (TAP) | 10 MHz | TCK fall -> TDO valid: 50 ns | CLOCK | CLOCK | CLOCK | like spi_target: SPI-target-like, TMS state machine in a logic cell |
| 1-Wire target | standard | master fall -> hold DQ low for a 0 (before tRL ends): 1 us | HOST | CHIP? | CHIP? | io fall event -> pad enable for a timed width |
| 1-Wire target | overdrive | master fall -> hold DQ low for a 0 (before tRL ends): 250 ns | CHIP? | CHIP? | CHIP? | io fall event -> pad enable for a timed width |
| USB low-speed device | 1.5 Mb/s | sample (NRZI, stuffing): 167 ns | CHIP | CHIP | CHIP | usb_device, usb_device_in, usb_device_rx @ 1.5 Mb/s |
| USB full-speed device | 12 Mb/s | sample: 20.8 ns | CHIP? | CHIP? | CHIP? | needs 4 clk/bit: exactly a 48 MHz chip clock |
| 10BASE-T (Manchester) | 10 Mb/s | half-bit edges and samples: 50 ns | CHIP | CHIP | CHIP | ethernet_rx, ethernet_tx_coded @ 10 Mb/s at a 40 MHz chip clock |
| CAN node | 125 kb/s | sample point with resync on edges: 1.2 us | HOST | CHIP? | CHIP? | CRC15 on the CRC PE + stuffing; can_window was on the window RTL |
| CAN node | 500 kb/s | sample point with resync on edges: 300 ns | CHIP? | CHIP? | CHIP? | CRC15 on the CRC PE + stuffing; can_window was on the window RTL |
| CAN node | 1 Mb/s | sample point with resync on edges: 150 ns | CHIP? | CHIP? | CHIP? | CRC15 on the CRC PE + stuffing; can_window was on the window RTL |
| HDMI-CEC follower | ~400 b/s | arbitration sample at 1.05 ms: 200 us | HOST | HOST | HOST | a slow timer + pad; cec_header_tx was on the window RTL |
| IR NEC RX (demodulated) | 562 us unit | measure marks/spaces: 100 us | HOST | HOST | CHIP? | timer capture |
| SENT RX | 3 us tick | measure fall-to-fall in ticks (+-0.5 tick): 1.5 us | HOST | CHIP? | CHIP? | timer capture of intervals into a shifter/register |
| I3C SDR target | 1 MHz | SCL fall -> SDA (push-pull tSCO, half period): 500 ns | CHIP~ | CHIP~ | CHIP~ | i3c_sdr_target (ENTDAA stops after 5 of 8 bytes) @ 625 kHz SCL |
| I3C SDR target | 12.5 MHz | SCL fall -> SDA (push-pull tSCO, half period): 40 ns | CLOCK | CLOCK | CLOCK | i3c_sdr_target (ENTDAA stops after 5 of 8 bytes) @ 625 kHz SCL |

| class | link-speed | MCU C | MicroPython |
|---|---|---|---|
| HOST | 23 | 14 | 1 |
| CHIP | 12 | 13 | 20 |
| CHIP~ | 10 | 12 | 15 |
| CHIP? | 8 | 14 | 17 |
| R1 | 1 | 1 | 1 |
| PINS | 2 | 2 | 2 |
| CLOCK | 14 | 14 | 14 |

- **HOST**: host alone (every deadline >= L): bit-banged through the chip or on host GPIO
- **CHIP**: tight loops on the chip, demonstrated on candidate 4
- **CHIP~**: tight loops on the chip: same primitives as a demonstrated program, or a demonstrated program at a higher rate than tested (within the fabric bound)
- **CHIP?**: tight loops on the chip, not yet demonstrated (a program to write)
- **R1**: fits only with the narrow-host-link pins (R1)
- **PINS**: needs more fast pins than even R1 gives
- **CLOCK**: a deadline below the chip's clock limits (50 MHz)
- `*`: every tight loop is pausable (the chip owns the clock): the host alone runs the function at a lower rate

### Reduction at L = 2 us (MCU C)

27 function-rates need the chip only for non-reactive timing: generic timed playback (host-prepared levels) and oversampled capture, bounded by stream bandwidth:

| function | rate | samples/s needed |
|---|---|---|
| UART RX | 1 MBd | 3.33 M |
| UART RX | 3 MBd | 10 M |
| UART TX | 115 kBd | 2.3 M |
| UART TX | 1 MBd | 20 M |
| MIDI in/out | 31.25 kBd | 0.625 M |
| DMX512 TX | 250 kBd | 5 M |
| SPI controller | 1 MHz | 2 M |
| SPI controller | 4 MHz | 8 M |
| SPI controller | 6.25 MHz | 12.5 M |
| JTAG controller | 1 MHz | 2 M |
| JTAG controller | 6.25 MHz | 12.5 M |
| SWD controller | 1 MHz | 2 M |
| SWD controller | 6.25 MHz | 12.5 M |
| MDIO controller | 2.5 MHz | 5 M |
| SD host, 1-bit | 400 kHz init | 0.8 M |
| SD host, 1-bit | 6.25 MHz | 12.5 M |
| SD host, 4-bit | 6.25 MHz | 12.5 M |
| SD host, 4-bit read only | 6.25 MHz | 12.5 M |
| QSPI flash controller | 6.25 MHz | 12.5 M |
| 1-Wire controller | overdrive | 2 M |
| I2S controller TX | 48 kHz x 32 | 3.07 M |
| WS2812 TX | 800 kHz | 6.67 M |
| IR NEC TX (38 kHz carrier) | 38 kHz | 0.76 M |
| USB low-speed device | 1.5 Mb/s | 6 M |
| 10BASE-T (Manchester) | 10 Mb/s | 20 M |
| CAN node | 125 kb/s | 0.833 M |
| SENT RX | 3 us tick | 0.667 M |

Reactive cores (a pin event, then a pin action, faster than the host):

| core | status on candidate 4 | evidence / plan | function-rates |
|---|---|---|---|
| shift out on an external clock | demo | spi_target | 5: JTAG target (TAP) @ 1 MHz, SPI target @ 1 MHz, SPI target @ 4 MHz |
| arbitration: compare own bit with the bus, drop out | failing | I3C ENTDAA stops after 5 of 8 bytes | 3: CAN node @ 1 Mb/s, CAN node @ 500 kb/s, I3C SDR target @ 1 MHz |
| wait on a level | demo | i2c controller vs stretching peer | 2: I2C controller @ 1 MHz, I2C controller @ 400 kHz |
| decide on a received byte (address match) | demo | i2c_target_rw | 2: I2C target @ 1 MHz, I2C target @ 400 kHz |
| reflex: hold a line on an edge until released | untested | io event -> logic latch -> pad; host flag releases | 2: I2C target, stretching @ 1 MHz, I2C target, stretching @ 400 kHz |
| reflex: hold a line on an edge for a timed width (bit-dependent) | untested | io event -> timer -> pad, gated by the next shifter bit | 2: 1-Wire target @ overdrive, 1-Wire target @ standard |
| prepared reply after packet end | demo | usb_device | 1: USB full-speed device @ 12 Mb/s |
| check on the fly, answer in the next bit | equiv | check_crc (coded frames), crc_link_trace | 1: CAN node @ 1 Mb/s |
| shift out on an external clock | demo | i3c_sdr_target | 1: I3C SDR target @ 1 MHz |
