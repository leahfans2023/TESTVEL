## Industrial Vision Detection Chain (Python)

- Camera connect → Light control → Preprocess → Gemini yes/no → Output (TCP/Modbus/S7 mock) → Web UI
- Mocked hardware drivers; real drivers can be integrated by replacing adapters in `app/camera`, `app/light`, and `app/comms`.

### Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q
python -m app.main  # starts pipeline + web UI
```

### Configuration
- Config file: `config.json` (auto-created on first run). Hot-reload (<100 ms) supported.
- JSON Schema: `app/schemas/config.schema.json`.

### Notes
- Modbus TCP server uses high port by default during tests to avoid root privileges.
- S7 client is simulated to avoid native dependencies; mapping examples are documented in `app/comms/mapper.py`.