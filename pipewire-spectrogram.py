#!/usr/bin/env python3
"""Local PipeWire/PulseAudio monitor -> FFT bands -> localhost WebSocket."""
import asyncio, json, math, os, shutil, signal, struct, subprocess, sys

HOST = "127.0.0.1"
PORT = 18765
TOKEN = "ntscope-v1-7c1a9d3e5b2f4a8c9d0e1f6a3b5c7d9e"
RATE = 48000
N = 1024
HOP = 512
BANDS = 64
clients = set()


def fft_real(samples):
    n = len(samples)
    a = [complex(samples[i] * (0.5 - 0.5 * math.cos(2 * math.pi * i / (n - 1))), 0.0) for i in range(n)]
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    length = 2
    while length <= n:
        angle = -2 * math.pi / length
        wlen = complex(math.cos(angle), math.sin(angle))
        half = length >> 1
        for start in range(0, n, length):
            w = 1 + 0j
            for k in range(start, start + half):
                u, v = a[k], a[k + half] * w
                a[k], a[k + half] = u + v, u - v
                w *= wlen
        length <<= 1
    return [abs(a[k]) * 2.0 / n for k in range(n // 2)]


def band_levels(samples):
    mags = fft_real(samples)
    result = []
    lo_hz, hi_hz = 35.0, 18000.0
    for i in range(BANDS):
        f0 = lo_hz * (hi_hz / lo_hz) ** (i / BANDS)
        f1 = lo_hz * (hi_hz / lo_hz) ** ((i + 1) / BANDS)
        b0 = max(1, int(f0 * N / RATE))
        b1 = min(len(mags), max(b0 + 1, int(f1 * N / RATE) + 1))
        value = max(mags[b0:b1], default=0.0)
        db = 20.0 * math.log10(max(1e-7, value * 5.0))
        norm = max(0.0, min(1.0, (db + 66.0) / 54.0))
        result.append(int((norm ** 0.78) * 255))
    return result


async def ws_send(writer, payload):
    data = json.dumps(payload, separators=(",", ":")).encode()
    n = len(data)
    if n < 126:
        header = bytes([0x81, n])
    elif n < 65536:
        header = bytes([0x81, 126]) + struct.pack("!H", n)
    else:
        header = bytes([0x81, 127]) + struct.pack("!Q", n)
    writer.write(header + data)
    await writer.drain()


async def capture_loop():
    while True:
        while not clients:
            await asyncio.sleep(0.4)
        sink = None
        try:
            pactl = shutil.which("pactl")
            parec = shutil.which("parec")
            if not parec:
                raise RuntimeError("parec not found. Install pulseaudio-utils (PipeWire PulseAudio compatibility tools).")
            if pactl:
                p = subprocess.run([pactl, "get-default-sink"], capture_output=True, text=True, timeout=3)
                if p.returncode == 0:
                    sink = p.stdout.strip() + ".monitor"
            device = sink or "@DEFAULT_MONITOR@"
            cmd = [parec, "--device", device, "--format=float32le", f"--rate={RATE}", "--channels=1", "--raw"]
            proc = await asyncio.create_sub process(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            print(f"[NT Spectrogram] Capturing PipeWire monitor: {device}", flush=True)
            samples = []
            while clients and proc.returncode is None:
                raw = await proc.stdout.read(HOP * 4)
                if not raw:
                    err = await proc.stderr.read(2048)
                    raise RuntimeError(err.decode(errors="replace").strip() or "Audio monitor ended.")
                usable = len(raw) - (len(raw) % 4)
                if usable:
                    samples.extend(struct.unpack("<" + "f" * (usable // 4), raw[:usable]))
                if len(samples) >= N:
                    frame = samples[:N]
                    del samples[:HOP]
                    bands = band_levels(frame)
                    dead = []
                    for writer in tuple(clients):
                        try:
                            await ws_send(writer, {"bands": bands})
                        except Exception:
                            dead.append(writer)
                    for writer in dead:
                        clients.discard(writer)
                await asyncio.sleep(0)
            if proc.returncode is None:
                proc.terminate()
                try: await asyncio.wait_for(proc.wait(), 1.5)
                except asyncio.TimeoutError:
                    proc.kill(); await proc.wait()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[NT Spectrogram] Audio capture error: {exc}", file=sys.stderr, flush=True)
            await asyncio.sleep(3)


async def client_handler(reader, writer):
    try:
        request = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
        lines = request.decode("latin1", errors="replace").split("\r\n")
        first = lines[0].split()
        if len(first) < 2 or first[1] != "/" + TOKEN:
            writer.write(b"HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n")
            await writer.drain()
            return
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1); headers[k.strip().lower()] = v.strip()
        key = headers.get("sec-websocket-key")
        if not key:
            return
        import base64, hashlib
        accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + accept + "\r\n\r\n").encode())
        await writer.drain()
        clients.add(writer)
        print("[NT Spectrogram] Zen client connected", flush=True)
        # Keep the connection alive; browser closes it on unload.
        while not reader.at_eof():
            try:
                data = await asyncio.wait_for(reader.read(256), 20)
                if not data: break
            except asyncio.TimeoutError:
                # Server-side ping frame.
                writer.write(b"\x89\x00"); await writer.drain()
    except Exception as exc:
        print(f"[NT Spectrogram] Client error: {exc}", file=sys.stderr, flush=True)
    finally:
        clients.discard(writer)
        try:
            writer.close(); await writer.wait_closed()
        except Exception: pass
        print("[NT Spectrogram] Zen client disconnected", flush=True)


async def main():
    server = await asyncio.start_server(client_handler, HOST, PORT)
    print(f"[NT Spectrogram] Listening on ws://{HOST}:{PORT}/{TOKEN}", flush=True)
    print("[NT Spectrogram] Audio is captured locally and is not transmitted off-device.", flush=True)
    producer = asyncio.create_task(capture_loop())
    async with server:
        await server.serve_forever()
    producer.cancel()


if __name__ == "__main__":
    try: asyncio.run(main())
    except KeyboardInterrupt: pass