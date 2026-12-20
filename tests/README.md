# Test Directory

This directory contains all test files for the Karaoke-Version.com automation project.

## Unit Tests (for CI/CD)
- **test_config.py** - Tests configuration loading and YAML parsing
- **test_main.py** - Tests automation class methods and functionality

Run with: `python -m pytest tests/test_*.py -v`

## Usage
```bash
# Run unit tests
python -m pytest tests/test_*.py -v

# Run specific inspection tool
python tests/test_login.py
python tests/extract_tracks.py
```