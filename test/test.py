# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, Timer

CLK_HZ = 10_000_000
BAUD = 9600
CLKS_PER_BIT = 1040  # 16 x 65, must match src/project.v

# ui_in pin state driven by the testbench
_pins = {"rx": 1, "ack": 0}


def _drive(dut):
    dut.ui_in.value = _pins["rx"] | (_pins["ack"] << 1)


def set_rx(dut, level):
    _pins["rx"] = level
    _drive(dut)


def set_ack(dut, level):
    _pins["ack"] = level
    _drive(dut)


def rx_data(dut):
    return int(dut.uo_out.value)


def valid(dut):
    return int(dut.uio_out.value) & 1


def frame_err(dut):
    return (int(dut.uio_out.value) >> 1) & 1


def busy(dut):
    return (int(dut.uio_out.value) >> 2) & 1


def overrun(dut):
    return (int(dut.uio_out.value) >> 3) & 1


def bit_time(baud=BAUD):
    return Timer(round(1e12 / baud), unit="ps")


async def reset(dut):
    clock = Clock(dut.clk, 100, unit="ns")  # 10 MHz
    cocotb.start_soon(clock.start())
    dut.ena.value = 1
    dut.uio_in.value = 0
    _pins.update(rx=1, ack=0)
    _drive(dut)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)


async def uart_send(dut, value, baud=BAUD, stop_bit=1):
    """Software UART transmitter: drives an 8N1 frame onto RX (ui_in[0])."""
    set_rx(dut, 0)  # start bit
    await bit_time(baud)
    for i in range(8):
        set_rx(dut, (value >> i) & 1)
        await bit_time(baud)
    set_rx(dut, stop_bit)
    await bit_time(baud)
    set_rx(dut, 1)


async def ack(dut):
    set_ack(dut, 1)
    await ClockCycles(dut.clk, 5)
    set_ack(dut, 0)
    await ClockCycles(dut.clk, 5)


async def wait_idle(dut):
    while busy(dut):
        await RisingEdge(dut.clk)


@cocotb.test()
async def test_idle_state(dut):
    await reset(dut)
    assert dut.uio_oe.value == 0x0F, "uio[3:0] must be outputs"
    assert valid(dut) == 0 and frame_err(dut) == 0 and busy(dut) == 0 and overrun(dut) == 0
    assert rx_data(dut) == 0
    await ClockCycles(dut.clk, 3 * CLKS_PER_BIT)
    assert valid(dut) == 0 and busy(dut) == 0


@cocotb.test()
async def test_receive_bytes(dut):
    await reset(dut)
    for value in [0x55, 0xA5, 0x00, 0xFF, 0x3C, ord("H"), ord("i")]:
        await uart_send(dut, value)
        await wait_idle(dut)
        dut._log.info(f"sent 0x{value:02X} received 0x{rx_data(dut):02X}")
        assert valid(dut) == 1, "VALID not set"
        assert frame_err(dut) == 0 and overrun(dut) == 0
        assert rx_data(dut) == value
        await ack(dut)
        assert valid(dut) == 0, "ACK must clear VALID"
        assert rx_data(dut) == value, "data must stay after ACK"
        await bit_time()


@cocotb.test()
async def test_busy_during_frame(dut):
    await reset(dut)
    task = cocotb.start_soon(uart_send(dut, 0x81))
    await ClockCycles(dut.clk, CLKS_PER_BIT)
    assert busy(dut) == 1 and valid(dut) == 0
    await task
    await wait_idle(dut)
    assert valid(dut) == 1 and rx_data(dut) == 0x81


@cocotb.test()
async def test_back_to_back_overrun(dut):
    """Frames sent with no gap are all received; not ACKing sets OVERRUN."""
    await reset(dut)
    for value in [0x12, 0x34, 0x56]:
        await uart_send(dut, value)
    await wait_idle(dut)
    assert rx_data(dut) == 0x56, "last byte must be held"
    assert valid(dut) == 1 and overrun(dut) == 1
    await ack(dut)
    assert valid(dut) == 0 and overrun(dut) == 0


@cocotb.test()
async def test_frame_error(dut):
    await reset(dut)
    await uart_send(dut, 0x42)
    await wait_idle(dut)
    await ack(dut)
    await uart_send(dut, 0x99, stop_bit=0)  # broken stop bit
    await wait_idle(dut)
    assert frame_err(dut) == 1, "FRAME_ERR not set"
    assert valid(dut) == 0, "bad frame must not set VALID"
    assert rx_data(dut) == 0x42, "bad frame must not overwrite data"
    await bit_time()
    await uart_send(dut, 0x24)  # a good frame clears FRAME_ERR
    await wait_idle(dut)
    assert frame_err(dut) == 0 and valid(dut) == 1 and rx_data(dut) == 0x24


@cocotb.test()
async def test_false_start_glitch(dut):
    """A short low pulse on idle RX is rejected by the start-bit check."""
    await reset(dut)
    set_rx(dut, 0)
    await Timer(10, unit="us")  # ~1/10 of a bit
    set_rx(dut, 1)
    await ClockCycles(dut.clk, 5)
    assert busy(dut) == 1, "falling edge should start the start-bit check"
    await ClockCycles(dut.clk, CLKS_PER_BIT)
    assert busy(dut) == 0, "glitch must be rejected"
    assert valid(dut) == 0 and frame_err(dut) == 0


@cocotb.test()
async def test_majority_vote_noise(dut):
    """A glitch on the centre sample of each data bit is outvoted."""
    await reset(dut)
    value = 0xC3

    async def noisy_send():
        set_rx(dut, 0)
        await bit_time()
        for i in range(8):
            level = (value >> i) & 1
            set_rx(dut, level)
            await Timer(round(1e12 / BAUD / 2) - 4_000_000, unit="ps")
            set_rx(dut, 1 - level)  # 8 us glitch over the centre sample
            await Timer(8, unit="us")
            set_rx(dut, level)
            await Timer(round(1e12 / BAUD / 2) - 4_000_000, unit="ps")
        set_rx(dut, 1)
        await bit_time()

    await noisy_send()
    await wait_idle(dut)
    assert valid(dut) == 1 and rx_data(dut) == value


@cocotb.test()
async def test_baud_tolerance(dut):
    """Senders 2% fast and 2% slow are still received."""
    await reset(dut)
    for baud, value in [(BAUD * 1.02, 0x5A), (BAUD * 0.98, 0xA5)]:
        await uart_send(dut, value, baud=baud)
        await wait_idle(dut)
        dut._log.info(f"{baud:.0f} baud: received 0x{rx_data(dut):02X}")
        assert valid(dut) == 1 and frame_err(dut) == 0 and rx_data(dut) == value
        await ack(dut)
        await bit_time()
