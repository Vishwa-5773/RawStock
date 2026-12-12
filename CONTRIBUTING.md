# Contributing to RawStock

Thank you for your interest in contributing to RawStock!

## Local Setup

1. Clone the repository and create a virtual environment:
   ```bash
   git clone https://github.com/Vishwa-5773/RawStock.git
   cd RawStock
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```
2. Install runtime and test dependencies:
   ```bash
   pip install -r requirements.txt pytest
   ```
3. Run the test suite:
   ```bash
   pytest -q
   ```

## Submitting Changes

1. Create a branch from `main`: `git checkout -b fix/short-description` or `feat/short-description`.
2. Keep changes focused and add or update tests in `tests/` for new behavior or bug fixes.
3. Make sure `pytest` passes locally before opening a pull request.
4. Open a pull request against `main` with a clear summary of what changed and why.

## Reporting Issues

When opening an issue, please include steps to reproduce, expected vs. actual behavior, and your Python/OS version.
