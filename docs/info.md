<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

This is a standalone 8-bit UART receiver. It listens on one pin for a standard UART frame, 8N1 (1 start bit, 8 data
bits LSB first, no parity, 1 stop bit), and presents the received byte on the 8 output pins.

- **Clock:** 10 MHz. **Baud rate:** 9600, using 16x oversampling. A 7-bit counter makes an oversample tick every 65
  clocks, and 16 ticks make one bit (1040 clocks). The baud error is 0.16%.
- **Start-bit check:** a falling edge on RX starts a frame. If RX is back high at the centre of the start bit, the
  edge is treated as a glitch and ignored.
- **Majority vote:** each bit is sampled three times around its centre (ticks 6, 7 and 8) and the majority value is
  used, so a short noise spike cannot flip a bit.
- **Control FSM:** four states: IDLE, START, DATA, STOP. The receiver returns to IDLE in the middle of the stop bit,
  so frames sent back to back with no gap are all received.
- **Status flags:** VALID is set when a good byte arrives. FRAME_ERR is set when the stop bit is low; that byte is
  discarded. OVERRUN is set when a new byte arrives while VALID is still set (the new byte replaces the old one).
  A rising edge on ACK clears all three flags.
- **Synchronizers:** RX and ACK each pass through a two-flop synchronizer.

## How to test

1. Set the project clock to 10 MHz and reset the design. VALID, FRAME_ERR, BUSY and OVERRUN (`uio[3:0]`) are low.
2. Connect the TX pin of a 3.3 V USB-UART adapter (FTDI, CP2102, CH340) to `ui[0]` (RX), and GND to GND.
3. Open a serial terminal at 9600 baud, 8N1, and type a character, for example `A`.
4. VALID (`uio[0]`) goes high and the byte (0x41 for `A`) appears on `uo[7:0]`.
5. Pulse `ui[1]` (ACK) high, then low, to clear VALID before the next byte. If you don't, OVERRUN (`uio[3]`) is set
   when the next byte arrives.

On the demo board, `uo[7:0]` also drives the 7-segment display, so each byte lights a different pattern of segments.

### Clock accuracy

The baud rate is the project clock divided by 1040, so any clock error becomes the same baud error. The receiver
tolerates about ±2% in total. On the demo board, the project clock is divided down from the RP2040 system clock. A
125 MHz system clock cannot produce exactly 10 MHz (125 / 12 = 10.42 MHz, 125 / 13 = 9.62 MHz), which would give a
baud rate about 4% off and wrong bytes. Check the clock frequency the board reports. If it is not 10.00 MHz, first set
the RP2040 system clock to a multiple of 10 MHz, for example `machine.freq(120_000_000)`.

### Voltage

The chip's inputs are 3.3 V only. Never connect a 5 V signal, such as a 5 V Arduino TX pin, to RX without a level
shifter or a resistor divider.

## External hardware

A 3.3 V USB-to-UART adapter (FTDI or similar), or a 3.3 V microcontroller, connected to RX (`ui[0]`) and GND.

## Credits

We gratefully acknowledge the Center of Excellence (CoE) in Integrated Circuits and Systems (ICAS) and the Department
of Electronics and Communication Engineering (ECE) for providing the necessary resources and guidance.

Special thanks to Dr. H V Ravish Aradhya (HoD - ECE), Dr. K R Usha Rani (Associate Dean - PG), Dr. K. S. Geetha
(Vice Principal) and Dr. K. N. Subramanya (Principal) for their constant encouragement and support in facilitating
this Tiny Tapeout SKY26e submission.
