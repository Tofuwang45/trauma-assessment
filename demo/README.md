# Website mockup (demonstração)

Visual preview of how the trauma-informed support chatbot would look on a
**website** channel (not a WhatsApp clone). All messages are scripted; nothing
is sent to Google Cloud or Meta.

## Languages

Use the **Português / English** bar at the very top of the page (teal strip).
The choice is remembered in `localStorage` for the next visit. Hotline numbers
stay the same (Brazilian services); only labels and scripted dialogue change.

If you still see the old layout, hard-refresh the page (Ctrl+Shift+R) or restart
the local server from the `demo/` folder.

## Preview locally

```bash
cd demo
python -m http.server 8765
```

Open [http://localhost:8765](http://localhost:8765) in your browser.

On Windows PowerShell from the repo root:

```powershell
cd demo; python -m http.server 8765
```

## Scenarios

Use the **Cenário** dropdown to switch between three flows:

1. **Conversa inicial** — voice in, voice out with expandable transcript.
2. **Áudio não compreendido** — low-confidence fallback, then typed follow-up.
3. **Situação elevada** — trafficking signs, hotlines 180/100, human handoff chip.

## Interactions (demo only)

- **Play** on voice bubbles animates a fake waveform (no audio file).
- **Microphone** shows a toast: recording is disabled.
- **Text send** in scenario 2 appends your message and a scripted bot reply.

## Next step (not implemented)

The same layout could later call a FastAPI endpoint wired to
`scripts/local_simulate.py` / the worker pipeline for a working local demo.
