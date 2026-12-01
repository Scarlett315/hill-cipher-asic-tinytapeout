<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->
![slideshow](../user_files/hill_cipher_pdf.pdf)

*This is a checked AI-generated documentation. A link to a (human-made) slideshow is above.*

## How it works

This project is a hardware **2×2 Hill cipher** that can both encrypt and decrypt. Letters are represented as numbers `A = 0, B = 1, … Z = 25`. You load a 2×2 key matrix $K$ and a 2×2 text matrix $P$ (two 2-letter blocks stored as columns), and the chip computes

$$C = K \cdot P \pmod{26}$$

for encryption. For decryption it first computes the modular inverse of the key and then multiplies by it:

$$K^{-1} = \det(K)^{-1} \cdot \operatorname{adj}(K) \pmod{26}, \qquad P = K^{-1} \cdot C \pmod{26}$$

where, for $K = \begin{pmatrix} a & b \\ c & d \end{pmatrix}$, $\det(K) = ad - bc$ and $\operatorname{adj}(K) = \begin{pmatrix} d & -b \\ -c & a \end{pmatrix}$.

### Block diagram

```
            ui_in / uio_in (load bus)
                     │
      ┌──────────────┼───────────────┐
      ▼              ▼               │
 ┌──────────┐  ┌───────────┐         │
 │ key_mem  │  │ text_mem  │         │
 │ (2×2)    │  │ (2×2)     │         │
 └────┬─────┘  └─────┬─────┘         │
      │              │               │
      ▼              │      ┌─────────────────────┐
 ┌──────────────────┐│      │ hill_cipher_        │
 │ modular_inverse  ││      │ controller (FSM)    │
 │ (decrypt only)   ││      └─────────────────────┘
 └────────┬─────────┘│
          ▼          │
   ┌─────────────┐   │
   │ inverse_mem │   │
   └──────┬──────┘   │
          ▼          ▼
   ┌──────────────┐  │
   │ key_selector │──┼──► A operand
   └──────────────┘  └──► B operand
          ┌────────────────────────┐
          │ matmul_mod26_top       │
          │  MAC (2-stage) → mod26 │
          └───────────┬────────────┘
                      ▼
               ┌────────────┐
               │ output_mem │──► uo_out[5:0]
               └────────────┘
```

### Modules

- **`hill_cipher_controller`** – Top-level FSM: `IDLE → LOAD → (INVERSE) → MULTIPLY → WRITE → IDLE`. On `start` it latches the `mode` pin (0 = encrypt, 1 = decrypt). In decrypt mode it runs the inverse unit before the multiplier. It pulses `done` for one clock cycle when the result is ready.
- **`mem`** – Small register-file memories (4 × 6-bit) for the key, the text, the inverse key and the output. Writes happen on the clock edge; reads are combinational.
- **`modular_inverse_top`** – Reads the 4 key entries, computes $\det(K)$, adds a bias of $650 = 25 \cdot 26$ so a negative determinant becomes positive before the mod, reduces it mod 26, and looks up its inverse in a table (`det_mod26_inv`). It then builds the adjugate (using $26 - b$ and $26 - c$ in place of $-b$ and $-c$), multiplies each entry by $\det^{-1}$, reduces mod 26 and writes the result to `inverse_mem`.
- **`key_selector`** – Sends the multiplier's read address to both key memories and passes back data from either the key (encrypt) or the inverse key (decrypt).
- **`matmul_mod26_top`** – Computes each output element $C_{ij} = \sum_k A_{ik} B_{kj}$ one at a time. It feeds operand pairs into a 2-stage pipelined multiply-accumulate unit (`mac`), waits one cycle for the pipeline to drain, then writes $C_{ij} \bmod 26$ to the output memory.
- **`mod26`** – A combinational restoring-division ("long division") circuit that returns `in mod 26`.

### Memory layout

All matrices are stored **row-major**: address = `row * 2 + col`.

| Address | Key $K$ | Text $P$ | Output $C$ |
|---------|---------|----------|------------|
| 0 | $K_{00}$ ($a$) | 1st letter of block 1 | 1st letter of block 1 |
| 1 | $K_{01}$ ($b$) | 1st letter of block 2 | 1st letter of block 2 |
| 2 | $K_{10}$ ($c$) | 2nd letter of block 1 | 2nd letter of block 1 |
| 3 | $K_{11}$ ($d$) | 2nd letter of block 2 | 2nd letter of block 2 |

Each 2-letter block is a **column** of $P$ (and of $C$), so a 4-letter message `W X Y Z` is loaded as addr0 = W, addr1 = Y, addr2 = X, addr3 = Z.

### Timing

At the default 50 MHz clock, encryption finishes about 20 clock cycles after `start` and decryption about 31 cycles after `start` (both well under 1 µs).

### Limitations

- Only keys whose determinant is coprime with 26 (i.e. $\det(K) \bmod 26 \in \{1,3,5,7,9,11,15,17,19,21,23,25\}$) can be inverted. With any other key, decrypt mode outputs all zeros. Encryption still works, but the result cannot be decrypted.
- Input values must be 0–25. The 6-bit bus can carry values up to 63, but those are not valid letters.
- The memories are not cleared by reset, so load all 4 key values and all 4 text values before the first run.

## How to test

### Pinout

| Pin | Direction | Function |
|-----|-----------|----------|
| `ui_in[5:0]` | in | `ld_data` – 6-bit value to load (0–25) |
| `ui_in[6]` | in | `ld_en` – write `ld_data` on the rising clock edge |
| `ui_in[7]` | in | `ld_sel` – 0 = text memory, 1 = key memory |
| `uio_in[1:0]` | in | `ld_addr` – load address (0–3) |
| `uio_in[2]` | in | unused |
| `uio_in[4:3]` | in | `rd_addr` – output memory read address (0–3) |
| `uio_in[5]` | in | `mode` – 0 = encrypt, 1 = decrypt |
| `uio_in[6]` | in | `start` – begin a computation |
| `uio_in[7]` | in | unused |
| `uo_out[5:0]` | out | `rd_data` – result value at `rd_addr` |
| `uo_out[6]` | out | `done` – one-cycle pulse when finished |
| `uo_out[7]` | out | always 0 |

All `uio` pins are configured as inputs.

### Procedure

1. **Reset:** hold `rst_n` low for at least one clock cycle, then release it.
2. **Load the key** (`ld_sel = 1`): for each address 0–3, set `uio_in[1:0]` to the address and `ui_in[5:0]` to the value, then hold `ld_en = 1` for one rising clock edge and set it back to 0.
3. **Load the text** (`ld_sel = 0`) the same way. Load plaintext to encrypt, or ciphertext to decrypt.
4. **Select the mode** on `uio_in[5]`, then pulse `start` (`uio_in[6]`) high for **one clock cycle**. If `start` stays high, the design restarts as soon as it returns to idle.
5. **Wait for `done`** (`uo_out[6]`). It is high for only one cycle, so either watch for the pulse or wait at least 40 cycles.
6. **Read the result:** set `rd_addr` (`uio_in[4:3]`) to 0–3 and read `uo_out[5:0]`. The read is combinational, so the value appears without waiting for a clock edge.

### Worked example (verified in simulation)

Key $K = \begin{pmatrix} 3 & 3 \\ 2 & 5 \end{pmatrix}$, plaintext **HELP**, split into blocks `HE` = (7, 4) and `LP` = (11, 15).

**Encrypt (`mode = 0`):**

| Address | Key | Text loaded | Output |
|---|---|---|---|
| 0 | 3 | 7 (H) | 7 (H) |
| 1 | 3 | 11 (L) | 0 (A) |
| 2 | 2 | 4 (E) | 8 (I) |
| 3 | 5 | 15 (P) | 19 (T) |

Reading the output column by column gives the ciphertext **HIAT**.

**Decrypt (`mode = 1`):** keep the same key and load the ciphertext `HIAT` into the text memory (addr0 = 7, addr1 = 0, addr2 = 8, addr3 = 19). The output is 7, 11, 4, 15, which reads column by column as **HELP**. Internally, $\det(K) = 9$, $9^{-1} \equiv 3 \pmod{26}$, and $K^{-1} = \begin{pmatrix} 15 & 17 \\ 20 & 9 \end{pmatrix}$.

### Testing with the Tiny Tapeout demo board

You can drive the pins from the RP2040/RP2350 on the demo board, for example with the Tiny Tapeout Commander app or a MicroPython script that sets `ui_in`/`uio_in`, toggles the clock and reads `uo_out`. You can also use the board's DIP switches for `ui_in` with a slow manual clock. In that case you still need to drive the `uio` inputs through the bidirectional PMOD header.

## External hardware

None required. The Tiny Tapeout demo board is enough: its RP2040/RP2350 can generate all inputs and read the outputs. You can optionally use the on-board DIP switches for `ui_in` and jumper wires or a PMOD-header breakout to drive the `uio_in` control/address pins by hand.

## GDS Viewer!!
![gds_image](../user_files/tinytapeout_gds_picture.png)
