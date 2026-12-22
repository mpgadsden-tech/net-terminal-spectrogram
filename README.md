# Net Terminal Spectrogram for Zen (Sine)

A real-time, scrolling spectrogram embedded in Zen's native sidebar media cards. The Zen-side script is a Sine JavaScript mod; the companion helper captures the default PipeWire/PulseAudio monitor locally, computes 64 logarithmic FFT bands, and streams only those band levels over a loopback WebSocket.

## Requirements

- Zen Browser with Sine installed.
- Sine permission enabled for JavaScript from unofficial sources.
- Bazzite / Linux with PipeWire and its PulseAudio compatibility interface (`pactl` and `parec`).
- Python 3 (standard library only; no pip packages).

## Install

1. In Zen, open Settings → Sine Mods. Enable installing JavaScript from unofficial sources.
2. In Sine's install box, paste `https://github.com/mpgadsden-tech/net-terminal-spectrogram` and install the mod. This is **not** a CSS-only Zen Store mod and not a WebExtension.
3. Close Zen completely.
4. Extract this ZIP and run `bash install-helper.sh` from the extracted directory.
5. Restart Zen and play audio in a background tab. The strip appears inside Zen's sidebar media card.

The helper starts a user systemd service but does not capture audio until the Zen mod connects. It binds only to 127.0.0.1 and uses a nontrivial local path token. The helper streams frequency magnitudes only; it does not record or save audio. Capture stops when no Zen client is connected.

## Check / stop / uninstall

```bash
systemctl --user status net-terminal-spectrogram.service
journalctl --user -u net-terminal-spectrogram.service -f
systemctl --user stop net-terminal-spectrogram.service
```

To uninstall the helper:

```bash
systemctl --user disable --now net-terminal-spectrogram.service
rm -f ~/.config/systemd/user/net-terminal-spectrogram.service ~/.local/bin/net-terminal-spectrogram.py
systemctl --user daemon-reload
```

To remove the Sine mod, disable/remove **Net Terminal Spectrogram** in Sine Mods.

## Troubleshooting

- If logs say `parec not found`, install the PipeWire PulseAudio compatibility utilities provided by your Bazzite image (the package is commonly named `pulseaudio-utils`).
- If the helper says the monitor cannot be opened, check `pactl get-default-sink` and `pactl list short sources`; the helper uses the default sink's `.monitor` source.
- If the card does not show a strip, verify the Sine JavaScript mod is enabled and restart Zen. Confirm Zen's native media controls are enabled (`zen.mediacontrols.enabled`).
- The strip is a desktop-output mix, not isolated to Zen. Other sounds playing through the same output will also appear.

## Safety and limitations

- The WebSocket listener is loopback-only (`127.0.0.1`), not exposed to the LAN.
- The helper does not store audio. It processes short in-memory sample windows and sends 64 FFT values.
- This is a first release; selector/layout compatibility must be confirmed against the user's Zen build. Sine JavaScript mods run in browser chrome and are more powerful than CSS-only mods. Review source before enabling unofficial JS.
