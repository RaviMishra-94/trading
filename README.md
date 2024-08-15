# Raju's Jainam Legs

## Version History

### Version 1.7 (Latest)
- Most efficient version to date
- Optimized for handling a large number of instruments

### Version 1.6
- Introduced websocket on port 5001
- **Limitations:**
  - High-frequency API calls to port 5001 (Flask route/REST endpoint) create a bottleneck when handling numerous instruments
  - Scalability issues under increased load

### Earlier Versions (1.0 - 1.5)
- Developmental stages leading to current implementation

## Installation

```
pip install -r requirements.txt
```

## Usage

1. Run the application
2. Open `http://127.0.0.1:5000` in your browser

## Requirements

- Python 3.x
- See `requirements.txt` for package dependencies
