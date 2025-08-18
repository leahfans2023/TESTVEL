## Industrial Vision Detection Chain (Camera → Light → Preprocess → Gemini → Comm → UI)

This project provides a runnable, modular skeleton for an industrial visual inspection chain:
- Camera connection (GenICam-ready interface with a dummy camera fallback)
- Light controller over TCP (dummy fallback)
- Image preprocessing (denoise, equalize, ROI crop, overlay)
- Gemini binary classification (yes/no + score) with mock fallback
- Results output over TCP JSON, Modbus TCP (server), and Siemens S7 (client)
- Web UI (FastAPI) to view image, overlays, parameters, logs, and status lamps
- JSON Schema–validated configuration with hot update

By default, the system runs fully with dummy camera/light and mock AI to be runnable on any machine. Enable real devices by adjusting `config.json`.

### Quick start
```bash
cd /workspace
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config.example.json config.json
python -m app.main --config /workspace/config.json
```

Open UI: `http://localhost:8000`

Run tests:
```bash
pytest -q
```

### Configuration
See `app/schema.json` and `config.example.json`.
Supports hot updates via the UI or by editing the file (best-effort if `watchdog` is available).

### Notes
- Gemini requires environment variable `GEMINI_API_KEY`. If unset, the mock AI is used.
- Modbus and S7 integrations are optional; if libraries are missing, they auto-disable with warnings.
- All timeouts/retries/degradation strategies are implemented with clear error codes in `app/errors.py`.

# TESTVEL