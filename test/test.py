# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

DW = 6  # signed operand width used by the design


def letter(c):
    """A=0, B=1, ... Z=25 -- lets you write test matrices as 4-letter words."""
    return ord(c.upper()) - ord('A')


def word(w):
    """'ASIC' -> [0, 18, 8, 2], matrix laid out row-major [[k0,k1],[k2,k3]]."""
    return [letter(c) for c in w]


def pack_ui_in(ld_data, ld_en, ld_sel):
    return ((ld_sel & 0x1) << 7) | ((ld_en & 0x1) << 6) | (ld_data & 0x3F)


def pack_uio_in(ld_addr, rd_addr, mode, start):
    return ((start & 0x1) << 6) | ((mode & 0x1) << 5) | \
           ((rd_addr & 0x3) << 3) | (ld_addr & 0x7)


async def load_word(dut, mode_bit, sel, addr, data):
    """Write one signed DW-bit value into plaintext_mem (sel=0) or key_mem (sel=1)."""
    dut.ui_in.value = pack_ui_in(data, 1, sel)
    dut.uio_in.value = pack_uio_in(addr, 0, mode_bit, 0)
    await ClockCycles(dut.clk, 1)
    dut.ui_in.value = pack_ui_in(data, 0, sel)
    await ClockCycles(dut.clk, 1)


async def run_case(dut, name, mode_bit, key, txt, expected, timeout_cycles=200):
    """
    Loads `key` (4 ints, [[k0,k1],[k2,k3]]) and `txt` (4 ints, the plaintext
    if mode_bit=0 or ciphertext if mode_bit=1), pulses start, waits for
    `done`, reads back the 4-entry output matrix, and asserts it matches
    `expected`.
    """
    dut._log.info(f"--- {name} (mode={'DECRYPT' if mode_bit else 'ENCRYPT'}) ---")
    dut._log.info(f"    key={key}  input={txt}  expected={expected}")

    for addr, val in enumerate(key):
        await load_word(dut, mode_bit, sel=1, addr=addr, data=val)

    for addr, val in enumerate(txt):
        await load_word(dut, mode_bit, sel=0, addr=addr, data=val)

    # pulse start for one cycle
    dut.uio_in.value = pack_uio_in(0, 0, mode_bit, 1)
    await ClockCycles(dut.clk, 1)
    dut.uio_in.value = pack_uio_in(0, 0, mode_bit, 0)

    # wait for done (uo_out[6])
    for _ in range(timeout_cycles):
        await ClockCycles(dut.clk, 1)
        if (int(dut.uo_out.value) >> 6) & 0x1:
            break
    else:
        assert False, f"{name}: design never asserted done within {timeout_cycles} cycles"

    # read back the output matrix
    results = []
    for addr in range(len(expected)):
        dut.uio_in.value = pack_uio_in(0, addr, mode_bit, 0)
        await ClockCycles(dut.clk, 1)
        raw = int(dut.uo_out.value) & 0x3F
        if raw & (1 << (DW - 1)):  # sign-extend, in case of genuinely negative ops
            raw -= (1 << DW)
        results.append(raw)

    dut._log.info(f"    got={results}")
    assert results == expected, f"{name}: expected {expected}, got {results}"


@cocotb.test()
async def test_project(dut):
    dut._log.info("Start")

    clock = Clock(dut.clk, 10, unit="us")
    cocotb.start_soon(clock.start())

    dut._log.info("Reset")
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)

    dut._log.info("Test project behavior")

    # ===================== EDIT MATRICES HERE =====================
    # Each matrix is [m0, m1, m2, m3] -> [[m0, m1], [m2, m3]].
    # word("ASIC") is a shortcut for entering 4-letter words as A=0..Z=25.

    # ---------- Test 1: Encryption ----------
    # KEY ASIC (0 18 / 8 2), PLAINTEXT BWSI (1 22 / 18 8) -> CIPHERTEXT MOSK (12 14 / 18 10)
    await run_case(
        dut, "Test 1: Encrypt ASIC(BWSI)",
        mode_bit=0,
        key=word("ASIC"),
        txt=word("BWSI"),
        expected=word("MOSK"),
    )

    # ---------- Test 2: Decryption ----------
    # KEY [[3,3],[2,5]] is invertible mod 26 (det=9, inverse=[[15,17],[20,9]]).
    # CIPHERTEXT [15,17,20,9] -> recovered PLAINTEXT [19,18,12,5]
    await run_case(
        dut, "Test 2: Decrypt with invertible key",
        mode_bit=1,
        key=[3, 3, 2, 5],
        txt=[15, 17, 20, 9],
        expected=[19, 18, 12, 5],
    )

    # ---------- Test 3: Round trip (encrypt then decrypt) ----------
    key = [3, 3, 2, 5]
    plaintext = [8, 15, 2, 19]  # arbitrary; edit freely

    # encrypt: compute expected ciphertext in Python to check against
    ciphertext = [
        (key[0] * plaintext[0] + key[1] * plaintext[2]) % 26,
        (key[0] * plaintext[1] + key[1] * plaintext[3]) % 26,
        (key[2] * plaintext[0] + key[3] * plaintext[2]) % 26,
        (key[2] * plaintext[1] + key[3] * plaintext[3]) % 26,
    ]
    await run_case(
        dut, "Test 3a: Round trip encrypt",
        mode_bit=0,
        key=key,
        txt=plaintext,
        expected=ciphertext,
    )
    await run_case(
        dut, "Test 3b: Round trip decrypt",
        mode_bit=1,
        key=key,
        txt=ciphertext,
        expected=plaintext,
    )

    dut._log.info("All tests passed")