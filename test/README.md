# Testbench for the 8-bit UART receiver

This testbench uses [cocotb](https://docs.cocotb.org/en/stable/) to drive `tt_um_ayush_hegde_uart_rx` through
[tb.v](tb.v). [test.py](test.py) contains a software UART transmitter that drives the RX pin (`ui_in[0]`) and checks:

| Test | What it checks |
|---|---|
| `test_idle_state` | After reset all flags are low, DATA is 0 and `uio[3:0]` are outputs |
| `test_receive_bytes` | 0x55, 0xA5, 0x00, 0xFF, 0x3C, `H` and `i` are received; ACK clears VALID |
| `test_busy_during_frame` | BUSY is high while a frame is being received |
| `test_back_to_back_overrun` | Three frames with no gap are received; not ACKing sets OVERRUN |
| `test_frame_error` | A low stop bit sets FRAME_ERR, keeps the old data, and the next good frame clears it |
| `test_false_start_glitch` | A 10 µs low pulse on idle RX is rejected |
| `test_majority_vote_noise` | An 8 µs spike over the centre of every data bit is outvoted |
| `test_baud_tolerance` | Senders at 9792 baud (+2%) and 9408 baud (-2%) are received |

The clock is 10 MHz (100 ns period), so one byte takes about 1.04 ms of simulated time.

## Setting up

```sh
pip install -r requirements.txt
```

You also need [Icarus Verilog](https://steveicarus.github.io/iverilog/) on your PATH.

## How to run

To run the RTL simulation on Linux or macOS:

```sh
make -B
```

On Windows, or anywhere without `make`, use the cocotb Python runner instead:

```sh
python run_local.py
```

Both print `TESTS=8 PASS=8 FAIL=0` when everything passes.

## Gate-level simulation

The `gl_test` job in the gds GitHub workflow runs these same tests on the hardened netlist after every push.

To run it locally, you need the SKY130 PDK (set `PDK_ROOT`). Copy the gate-level netlist produced by hardening to
`gate_level_netlist.v` in this folder, then run:

```sh
make -B GATES=yes
```

## How to view the waveform file

Each run writes `tb.fst` in this folder. Add `clk`, `ui_in`, `uo_out` and `uio_out` to see RX and the received bytes.

Using GTKWave:

```sh
gtkwave tb.fst tb.gtkw
```

Using Surfer:

```sh
surfer tb.fst
```

You can also drag `tb.fst` onto [app.surfer-project.org](https://app.surfer-project.org) in a browser.

To save VCD instead of FST, edit tb.v to use `$dumpfile("tb.vcd");` and run `make -B FST=`.
