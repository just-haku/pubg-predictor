# PUBG Match Telemetry Spatial Analytics Tool

A clean, modular Python codebase for harvesting and processing official PlayerUnknown's Battlegrounds (PUBG) match telemetry data. This tool is designed to isolate macro-level spatial telemetry metrics—specifically map configurations, flight paths (plane vectors), and periodic safe zone (circle) coordinates—and convert them from large raw event logs into lightweight, structured datasets.

---

## Features

### 1. Telemetry Harvesting
- **Samples API Batch Retrieval**: Connects to the PUBG Developer API sample endpoint to safely query and extract raw, historical match UUIDs.
- **Asset Isolation**: Queries individual match details to locate CDN-hosted telemetry links (`.json.gz`).
- **Memory-Efficient Stream Decompression**: Safely streams and decompresses the gzip telemetry payloads directly in memory using standard libraries (`gzip`, `io`), avoiding disk writes for heavy temporary payloads.

### 2. Vector Coordinate Extraction
- **Flight Path Resolution**: Filters early match `LogPlayerPosition` data where character states are designated as `"Transport"` to chart player positions while they remain inside the deployment plane.
- **Flight Vectors**: Accumulates localized coordinates to map flight vectors across various matches and game types.

### 3. Spatial Distribution Processing
- **Safe Zone Evolution**: Parses `LogGameStatePeriodic` telemetry events to extract safe zone (white circle) coordinate shifts and bounding radii.
- **Spatial Metric Normalization**: Provides scaling conversion to normalize raw centimeter coordinate measurements into relative standard spatial coordinate grids.

---

## Architectural Overview & Coordinate Scaling

PUBG telemetry events record positions using absolute coordinate values in centimeters ($cm$). For example, an $8 \times 8 \text{ km}$ map (such as Erangel or Miramar) spans from coordinate $0$ to $800,000$ along both the X and Y axes. 

```
   (0, 0) ───────────────────────────────────┐
     │                                       │
     │            PUBG Map Grid              │
     │           (Centimeters Scale)         │
     │                                       │
     │      (x, y) = [0, 800000]             │
     │                                       │
     │                                       │
     └───────────────────────────────────────┘ (800000, 800000)
```

To enable comparative, multi-map, and map-agnostic spatial analysis, this tool normalizes these coordinates:
- **Centimeters to Meters**: Divide by $100$ (e.g., $800,000 \text{ cm} \rightarrow 8,000 \text{ meters}$).
- **Normalized Units**: Coordinates are divided by a reference grid boundary (typically $800,000.0$) to scale positions into the range $[0.0, 1.0]$. This normalization enables consistent spatial plotting and modeling across maps of different dimensions.

---

## Setup Guide

### Prerequisites
- Python 3.9 or higher
- A registered PUBG Developer API Key (obtainable via the [PUBG Developer Portal](https://developer.pubg.com/))

### Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/just-haku/pubg-predictor.git
   cd pubg-predictor
   ```

2. **Install the dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure Environment Variables**:
   Create a `.env` file in the root directory (a template is provided in the repository) and populate it with your PUBG developer key:
   ```env
   PUBG_API_KEY="YOUR_ACTUAL_API_KEY_HERE"
   ```

---

## Usage Example

```python
from src.harvester import PUBGTelemetryHarvester
from src.processor import TelemetrySpatialProcessor

# Initialize the harvester (automatically loads API key from .env)
harvester = PUBGTelemetryHarvester()

# 1. Fetch sample matches
match_ids = harvester.fetch_sample_match_ids()

if match_ids:
    target_match = match_ids[0]
    
    # 2. Extract telemetry CDN URL
    telemetry_url = harvester.get_telemetry_url(target_match)
    
    if telemetry_url:
        # 3. Stream and decompress events in memory
        events = harvester.download_telemetry(telemetry_url)
        
        # 4. Process telemetry spatial elements
        processor = TelemetrySpatialProcessor(events, target_match)
        data = processor.run_spatial_pipeline()
        
        print(f"Map: {data['map_name']}")
        print(f"Parsed {len(data['plane_vector_df'])} plane coordinates.")
        print(f"Parsed {len(data['safe_zone_df'])} circle adjustments.")
        
        # 5. Export lightweight CSVs
        plane_csv, safe_csv = processor.export_to_csv(data)
```
