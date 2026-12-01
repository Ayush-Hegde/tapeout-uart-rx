![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# 8-Bit UART Receiver (8N1, 9600 baud)

A small [Tiny Tapeout](https://tinytapeout.com) ASIC for the SKY130 process (TTSKY26e shuttle). It receives a standard
UART serial frame on one pin and outputs the byte on 8 parallel pins, so any USB-to-UART adapter or 3.3 V
microcontroller can send data to it. It is the companion to the
[8-bit UART transmitter](https://github.com/Ayush-Hegde/Tapeout).

- **Frame:** 8N1 (1 start bit, 8 data bits LSB first, no parity, 1 stop bit)
- **Clock:** 10 MHz
- **Baud rate:** 9600 (16x oversampling, 10 MHz / 65 / 16, 0.16% error)
- **Noise rejection:** start-bit glitch check and 3-sample majority vote per bit
- **Status flags:** VALID, FRAME_ERR, BUSY, OVERRUN
- **Size:** 1x1 tile
- **Layout viewer:** https://ayush-hegde.github.io/tapeout-uart-rx/
- **Datasheet:** [docs/info.md](docs/info.md)

## How it works

| Block | Description |
|---|---|
| RX synchronizer | 2-flop synchronizer on the asynchronous RX line |
| Oversample counter | 7-bit counter producing a tick every 65 clocks (16 ticks per bit) |
| Tick counter | 4-bit counter that tracks the position inside the current bit |
| Majority voter | Samples at ticks 6, 7 and 8 (the bit centre); the majority value is used |
| Control FSM | 4 states: IDLE, START, DATA, STOP |
| Shift register | 8-bit register that shifts in one bit per bit period, LSB first |
| Output register | Holds the last good byte on `uo[7:0]` |
| Flags | VALID, FRAME_ERR and OVERRUN, cleared by a rising edge on ACK |

A falling edge on RX starts a frame. If RX is high again at the centre of the start bit, the edge was a glitch and
the receiver goes back to IDLE. Otherwise it samples the 8 data bits and the stop bit at their centres. A high stop
bit copies the byte to the outputs and sets VALID; a low stop bit sets FRAME_ERR and discards the byte. The receiver
returns to IDLE in the middle of the stop bit, so frames sent back to back are all caught. The source is in
[src/project.v](src/project.v).

## Pinout

| Pin | Direction | Function |
|---|---|---|
| `ui[0]` | in | RX serial line (idles high) |
| `ui[1]` | in | ACK, a rising edge clears VALID, FRAME_ERR and OVERRUN |
| `uo[7:0]` | out | DATA, the last byte received correctly |
| `uio[0]` | out | VALID, a new byte is waiting |
| `uio[1]` | out | FRAME_ERR, the last frame had a low stop bit |
| `uio[2]` | out | BUSY, high while a frame is being received |
| `uio[3]` | out | OVERRUN, a byte arrived while VALID was still set |

All other pins are unused.

## Testing

### Simulation

The cocotb testbench in [test/](test) contains a software UART transmitter that drives the RX pin. It checks:

- the idle state after reset
- several bytes (0x55, 0xA5, 0x00, 0xFF, 0x3C, "Hi") and that ACK clears VALID
- BUSY during a frame
- back-to-back frames with no gap, and OVERRUN when VALID is not acknowledged
- FRAME_ERR on a low stop bit, with the old data kept
- rejection of a short glitch on idle RX
- the majority vote, with an 8 µs noise spike over the centre of every data bit
- senders running 2% fast and 2% slow

```sh
cd test
make -B              # Linux / macOS
python run_local.py  # Windows, no make needed
```

The GitHub Actions workflows run the same tests on the RTL and on the gate-level netlist after hardening.

### On the chip

1. On the Tiny Tapeout demo board, select this project and set the clock to 10 MHz.
2. Connect the TX pin of a 3.3 V USB-UART adapter to `ui[0]` (RX), and GND to GND.
3. Open a serial terminal at 9600 baud, 8N1, and type a character.
4. VALID (`uio[0]`) goes high and the byte appears on `uo[7:0]` (and on the 7-segment display).
5. Pulse `ui[1]` (ACK) high and low to clear VALID before the next byte.

Things to watch on real hardware:

- **Clock accuracy.** The baud rate is the clock divided by 1040, and the receiver tolerates only about 2% error. If
  the board reports a clock that is not exactly 10.00 MHz (a 125 MHz RP2040 clock can only make 9.62 or 10.42 MHz),
  set the RP2040 system clock to a multiple of 10 MHz first, for example `machine.freq(120_000_000)`.
- **Voltage.** The inputs are 3.3 V only. Never connect a 5 V TX pin (such as a 5 V Arduino) to RX without a level
  shifter or resistor divider.

See the [datasheet](docs/info.md) for details.

## Open-source flow

| Step | Tool |
|---|---|
| Simulation | Icarus Verilog + cocotb |
| Synthesis | Yosys + ABC |
| Floorplan, place, CTS, route | OpenROAD (via LibreLane) |
| Static timing | OpenSTA |
| DRC / LVS | Magic / Netgen |
| PDK | SkyWater SKY130 |

## Author

Ayush Hegde, [@Ayush-Hegde](https://github.com/Ayush-Hegde)

Licensed under [Apache 2.0](LICENSE).
