# icloud-photos-mcp

MCP server that queries your macOS Photos library for cities and dates where photos were taken.

## Requirements

- **macOS** (uses Apple's PhotoKit framework)
- Python 3.11+
- Photos app with iCloud Photos enabled (metadata is available even for cloud-only assets)

## Install

```bash
cd /Users/mario.roman/source/icloud-photos-mcp
uv sync
```

## Usage

Run as an MCP server:

```bash
uv run icloud-photos-mcp
```

On first run, macOS will prompt for Photos access — grant it.

### MCP Configuration

Add to your Claude Code / Cursor MCP config:

```json
{
  "mcpServers": {
    "icloud-photos": {
      "command": "uv",
      "args": ["run", "--directory", "/Users/mario.roman/source/icloud-photos-mcp", "icloud-photos-mcp"]
    }
  }
}
```

## Tools

### `list_photo_locations`

Returns `[{city, date, photos}]` — cities and dates where photos were taken, sorted by date.

Parameters:
- `start_date` (optional): YYYY-MM-DD
- `end_date` (optional): YYYY-MM-DD
- `limit` (optional): max photos to scan (default 500)

### `list_cities`

Returns `[{city, photos}]` — unique cities sorted by photo count.

Parameters:
- `start_date` (optional): YYYY-MM-DD
- `end_date` (optional): YYYY-MM-DD
- `limit` (optional): max photos to scan (default 1000)

## Notes

- Reverse geocoding is rate-limited by Apple (~50/min). The server deduplicates by ~1km grid cells to minimize API calls.
- Cloud-only photos still have location/date metadata in the local Photos database — no download needed.
