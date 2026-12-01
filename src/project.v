/*
 * Copyright (c) 2026 Ayush Hegde
 * SPDX-License-Identifier: Apache-2.0
 *
 * 8-bit UART receiver, 8N1 frame (1 start, 8 data LSB-first, 1 stop).
 * Clock 10 MHz, 9600 baud, 16x oversampling:
 *   65 clocks per oversample tick (10_000_000 / (9600 * 16) = 65.1)
 *   16 ticks per bit = 1040 clocks per bit (0.16% baud error)
 * Each bit is decided by a 3-sample majority vote at ticks 6, 7, 8
 * (around the bit centre), so a short glitch cannot flip a bit.
 *
 *   ui_in[0]    : RX serial line (idles high)
 *   ui_in[1]    : ACK - rising edge clears VALID, OVERRUN and FRAME_ERR
 *   uo_out[7:0] : last byte received correctly
 *   uio_out[0]  : VALID     - a new byte is waiting in uo_out
 *   uio_out[1]  : FRAME_ERR - the last frame had a low stop bit
 *   uio_out[2]  : BUSY      - a frame is being received
 *   uio_out[3]  : OVERRUN   - a byte arrived while VALID was still set
 */

`default_nettype none

module tt_um_ayush_hegde_uart_rx (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  localparam [6:0] CLKS_PER_TICK = 7'd65;  // 10_000_000 / (9600 * 16)

  localparam [1:0] S_IDLE  = 2'd0,
                   S_START = 2'd1,
                   S_DATA  = 2'd2,
                   S_STOP  = 2'd3;

  // Two-flop synchronizer for the asynchronous RX line (resets to idle-high)
  reg [1:0] rx_sync;
  always @(posedge clk) begin
    if (!rst_n) rx_sync <= 2'b11;
    else        rx_sync <= {rx_sync[0], ui_in[0]};
  end
  wire rx = rx_sync[1];

  // Two-flop synchronizer + rising-edge detect for the asynchronous ACK pin
  reg [2:0] ack_sync;
  always @(posedge clk) begin
    if (!rst_n) ack_sync <= 3'b000;
    else        ack_sync <= {ack_sync[1:0], ui_in[1]};
  end
  wire ack_rise = ack_sync[1] & ~ack_sync[2];

  reg [1:0] state;
  reg [6:0] tick_cnt;  // clocks within one oversample tick
  reg [3:0] os_cnt;    // oversample ticks within one bit
  reg [2:0] bit_idx;
  reg [1:0] samples;   // samples taken at ticks 6 and 7
  reg [7:0] shreg;
  reg [7:0] data;
  reg       valid;
  reg       frame_err;
  reg       overrun;

  wire os_tick  = (tick_cnt == CLKS_PER_TICK - 7'd1);
  wire decide   = os_tick && (os_cnt == 4'd8);   // third sample, bit centre + 1 tick
  wire bit_end  = os_tick && (os_cnt == 4'd15);
  // Majority of the samples at ticks 6, 7 and 8
  wire majority = (samples[1] & samples[0]) | (samples[1] & rx) | (samples[0] & rx);

  always @(posedge clk) begin
    if (!rst_n) begin
      state     <= S_IDLE;
      tick_cnt  <= 7'd0;
      os_cnt    <= 4'd0;
      bit_idx   <= 3'd0;
      samples   <= 2'b11;
      shreg     <= 8'd0;
      data      <= 8'd0;
      valid     <= 1'b0;
      frame_err <= 1'b0;
      overrun   <= 1'b0;
    end else begin
      if (ack_rise) begin
        valid     <= 1'b0;
        frame_err <= 1'b0;
        overrun   <= 1'b0;
      end

      if (state == S_IDLE) begin
        tick_cnt <= 7'd0;
        os_cnt   <= 4'd0;
        if (!rx) state <= S_START;  // falling edge of the start bit
      end else begin
        tick_cnt <= os_tick ? 7'd0 : tick_cnt + 7'd1;
        if (os_tick) begin
          os_cnt <= os_cnt + 4'd1;
          if (os_cnt == 4'd6 || os_cnt == 4'd7) samples <= {samples[0], rx};
        end

        case (state)
          S_START: begin
            if (decide && majority) state <= S_IDLE;  // glitch, not a start bit
            if (bit_end) begin
              bit_idx <= 3'd0;
              state   <= S_DATA;
            end
          end

          S_DATA: begin
            if (decide) shreg <= {majority, shreg[7:1]};
            if (bit_end) begin
              if (bit_idx == 3'd7) state <= S_STOP;
              bit_idx <= bit_idx + 3'd1;
            end
          end

          S_STOP: if (decide) begin
            // Return to IDLE at mid-stop-bit so back-to-back frames are caught
            state <= S_IDLE;
            if (majority) begin
              data      <= shreg;
              valid     <= 1'b1;
              overrun   <= ~ack_rise & (overrun | valid);
              frame_err <= 1'b0;
            end else begin
              frame_err <= 1'b1;
            end
          end

          default: state <= S_IDLE;
        endcase
      end
    end
  end

  wire busy = (state != S_IDLE);

  assign uo_out  = data;
  assign uio_out = {4'b0, overrun, busy, frame_err, valid};
  assign uio_oe  = 8'b0000_1111;

  // List all unused inputs to prevent warnings
  wire _unused = &{ena, ui_in[7:2], uio_in, 1'b0};

endmodule
