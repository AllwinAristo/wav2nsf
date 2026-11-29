#!/usr/bin/env python3
import sys
import os
import wave
import struct
import subprocess
import tempfile

TARGET_RATE = 33144
CHUNK_BYTES = 4032
SAMPLES_PER_CHUNK = CHUNK_BYTES * 8  # 32,256 samples (~0.97321s = 58.4887 NTSC frames)
MAX_BANKS = 255


def load_and_resample_wav(wav_path):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", wav_path,
                "-ac", "1", "-ar", str(TARGET_RATE),
                "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                "-c:a", "pcm_s16le", tmp_path
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        with wave.open(tmp_path, "rb") as wf:
            raw = wf.readframes(wf.getnframes())
            samples = struct.unpack(f"<{len(raw)//2}h", raw)
            return [s / 32768.0 for s in samples]
    except (FileNotFoundError, subprocess.CalledProcessError):
        with wave.open(wav_path, "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            raw = wf.readframes(wf.getnframes())

        if sampwidth == 2:
            ints = struct.unpack(f"<{len(raw)//2}h", raw)
            mono = [
                sum(ints[i : i + n_channels]) / (n_channels * 32768.0)
                for i in range(0, len(ints), n_channels)
            ]
        elif sampwidth == 1:
            ints = struct.unpack(f"<{len(raw)}B", raw)
            mono = [
                (sum(ints[i : i + n_channels]) / n_channels - 128.0) / 128.0
                for i in range(0, len(ints), n_channels)
            ]
        else:
            raise ValueError("Unsupported WAV bit depth.")

        ratio = framerate / TARGET_RATE
        out_len = int(len(mono) / ratio)
        resampled = []
        for i in range(out_len):
            pos = i * ratio
            idx = int(pos)
            frac = pos - idx
            val = mono[idx] * (1.0 - frac) + mono[idx + 1] * frac if idx + 1 < len(mono) else mono[idx]
            resampled.append(max(-1.0, min(1.0, val)))
        return resampled
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def encode_dpcm_chunks(float_samples):
    rem = len(float_samples) % SAMPLES_PER_CHUNK
    if rem != 0:
        float_samples.extend([0.0] * (SAMPLES_PER_CHUNK - rem))

    total_chunks = min(len(float_samples) // SAMPLES_PER_CHUNK, MAX_BANKS)
    chunks = []
    dac = 64

    for c in range(total_chunks):
        chunk_bytes = bytearray(CHUNK_BYTES)
        base = c * SAMPLES_PER_CHUNK
        for byte_idx in range(CHUNK_BYTES):
            out_byte = 0
            for bit in range(8):
                target = int((float_samples[base + byte_idx * 8 + bit] * 0.92 + 1.0) * 63.5)
                if target >= dac:
                    out_byte |= (1 << bit)
                    if dac <= 125:
                        dac += 2
                else:
                    if dac >= 2:
                        dac -= 2
            chunk_bytes[byte_idx] = out_byte
        chunks.append(bytes(chunk_bytes))

    return chunks


def build_6502_driver(num_banks):
    """
    Assembles a 64-byte ($C000-$C03F) NMI-timed 6502 driver placed identically at the
    start of every 4KB bank.
    INIT = $C000 (offset 0x00, 40 bytes -> ends at 0x27)
    PLAY = $C028 (offset 0x28, 36 bytes -> ends at 0x4B; wait: total 76 bytes!)
    Sample data starts at $C080 (offset 0x80), using 3968 bytes ($F80, $4013 = $F8) per bank!
    """
    # Using 128-byte ($C000-$C07F) code space gives plenty of room with zero tight packing:
    # Sample address = $C080 -> $4012 = ($C080 - $C000) / $40 = $02
    # Sample length  = 3968 bytes ($F80) -> $4013 = $F8 -> ($F8 * 16) + 1 = 3969 bytes
    # 3968 bytes = 31,744 samples @ 33,143.94 Hz = 0.95776 seconds = 57.560 NTSC frames!
    # 16-bit fractional step per frame: 65536 / 57.560 = 1138.56 -> $0473 (1139)!

    code = bytearray(128)

    # --- INIT at $C000 (offset 0x00) ---
    init_asm = bytes([
        0x78,                   # 00: SEI
        0xA9, 0x00,             # 01: LDA #$00
        0x8D, 0x15, 0x40,       # 03: STA $4015      ; Silence APU
        0x8D, 0xFC, 0x5F,       # 06: STA $5FFC      ; Map Bank 0 to $C000-$CFFF
        0x85, 0x00,             # 09: STA $00        ; current_bank = 0
        0x85, 0x01,             # 0B: STA $01        ; frac_lo = 0
        0x85, 0x02,             # 0D: STA $02        ; frac_hi = 0
        0xA9, 0x40,             # 0F: LDA #$40       ; Center 7-bit DAC at 64
        0x8D, 0x11, 0x40,       # 11: STA $4011
        0xA9, 0x0F,             # 14: LDA #$0F       ; Rate $0F (33.14 kHz), IRQ disabled
        0x8D, 0x10, 0x40,       # 16: STA $4010
        0xA9, 0x02,             # 19: LDA #$02       ; Sample addr = $C000 + ($02 * $40) = $C080
        0x8D, 0x12, 0x40,       # 1B: STA $4012
        0xA9, 0xF8,             # 1E: LDA #$F8       ; Sample len = ($F8 * 16) + 1 = 3969 bytes
        0x8D, 0x13, 0x40,       # 20: STA $4013
        0xA9, 0x10,             # 23: LDA #$10       ; Start DMC playback immediately
        0x8D, 0x15, 0x40,       # 25: STA $4015
        0x60,                   # 28: RTS
    ])

    # --- PLAY at $C030 (offset 0x30) ---
    play_asm = bytes([
        0x18,                   # 30: CLC
        0xA5, 0x01,             # 31: LDA $01
        0x69, 0x73,             # 33: ADC #$73       ; Add low byte ($73)
        0x85, 0x01,             # 35: STA $01
        0xA5, 0x02,             # 37: LDA $02
        0x69, 0x04,             # 39: ADC #$04       ; Add high byte ($04) -> +$0473/frame
        0x85, 0x02,             # 3B: STA $02
        0x90, 0x1A,             # 3D: BCC done (+26 -> 0x59)
        0xE6, 0x00,             # 3F: INC $00        ; Overflow -> next bank
        0xA5, 0x00,             # 41: LDA $00
        0xC9, num_banks,        # 43: CMP #num_banks
        0x90, 0x04,             # 45: BCC swap (+4 -> 0x4B)
        0xA9, 0x00,             # 47: LDA #$00       ; Loop back to bank 0
        0x85, 0x00,             # 49: STA $00
        0x8D, 0xFC, 0x5F,       # 4B: STA $5FFC      ; Switch $C000-$CFFF bank
        0xA9, 0x00,             # 4E: LDA #$00       ; Reset DMC channel cleanly
        0x8D, 0x15, 0x40,       # 50: STA $4015
        0xA9, 0x10,             # 53: LDA #$10       ; Trigger next 3968-byte chunk
        0x8D, 0x15, 0x40,       # 55: STA $4015
        0x60,                   # 58: RTS            ; (0x3F + 26 = 0x59? Wait: 0x3F + 0x19 = 0x58!)
    ])

    # Fix exact BCC branch offset to RTS at 0x58:
    # Next instruction after BCC is at 0x3F. Target RTS is at 0x58. Offset = 0x58 - 0x3F = 0x19 (25).
    play_list = bytearray(play_asm)
    play_list[14] = 0x19

    code[0x00 : 0x00 + len(init_asm)] = init_asm
    code[0x30 : 0x30 + len(play_list)] = play_list
    return bytes(code)


# Update chunk constants to match $C080 sample start (3968 bytes per 4096-byte bank)
CHUNK_BYTES = 3968
SAMPLES_PER_CHUNK = CHUNK_BYTES * 8  # 31,744 samples (~0.95776s)


def build_nsf(wav_path, nsf_path, title="DPCM Stream", artist="NES 2A03"):
    print(f"Loading & resampling '{wav_path}' to {TARGET_RATE} Hz...")
    samples = load_and_resample_wav(wav_path)

    print("Encoding 1-bit delta-modulated DPCM banks...")
    chunks = encode_dpcm_chunks(samples)
    num_banks = len(chunks)
    duration_sec = (num_banks * SAMPLES_PER_CHUNK) / TARGET_RATE
    print(f"Packed {num_banks} banks ({num_banks * 4} KB) -> {duration_sec:.2f} seconds of gapless audio.")

    driver = build_6502_driver(num_banks)

    header = bytearray(128)
    header[0:5] = b"NESM\x1a"
    header[5] = 0x01
    header[6] = 0x01
    header[7] = 0x01
    struct.pack_into("<H", header, 8, 0x8000)   # Load address = $8000
    struct.pack_into("<H", header, 10, 0xC000)  # Init address = $C000
    struct.pack_into("<H", header, 12, 0xC030)  # Play address = $C030 (exact match!)

    title_bytes = title.encode("ascii", "ignore")[:31]
    artist_bytes = artist.encode("ascii", "ignore")[:31]
    header[14 : 14 + len(title_bytes)] = title_bytes
    header[46 : 46 + len(artist_bytes)] = artist_bytes
    header[78:94] = b"2026 DPCM Stream"

    struct.pack_into("<H", header, 110, 16639)  # NTSC speed (60.0988 Hz)
    header[112:120] = bytes([0, 0, 0, 0, 0, 0, 0, 0])
    struct.pack_into("<H", header, 120, 19997)  # PAL speed
    header[122] = 0x00                          # NTSC only
    header[123] = 0x00                          # Pure 2A03

    banks_data = bytearray()
    for chunk in chunks:
        bank = bytearray(4096)
        bank[0:128] = driver
        bank[128 : 128 + CHUNK_BYTES] = chunk
        banks_data.extend(bank)

    with open(nsf_path, "wb") as f:
        f.write(header)
        f.write(banks_data)

    print(f"Successfully generated '{nsf_path}' ({os.path.getsize(nsf_path) // 1024} KB).")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python3 wav2nsf.py <input.wav> <output.nsf> [Title] [Artist]")
        sys.exit(1)

    in_wav = sys.argv[1]
    out_nsf = sys.argv[2]
    song_title = sys.argv[3] if len(sys.argv) > 3 else os.path.splitext(os.path.basename(in_wav))[0]
    song_artist = sys.argv[4] if len(sys.argv) > 4 else "2A03 DPCM"

    build_nsf(in_wav, out_nsf, song_title, song_artist)