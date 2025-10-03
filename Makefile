# Makefile: setup environments and run apps on macOS/Windows
# Usage examples:
#  make setup-env-mac
#  make setup-env-windows
#  make start              # default: start analysis
#  make start-analysis
#  make start-calibration

SHELL := /bin/bash
DEPS := pyserial numpy scipy matplotlib pandas openpyxl

.PHONY: help setup-env-mac setup-env-windows start start-analysis start-calibration clean-venv

help:
	@echo "Available targets:"
	@echo "  setup-env-mac        Create .venv and install deps (macOS)"
	@echo "  setup-env-windows    Create .venv and install deps (Windows)"
	@echo "  start                Start analysis app (prefers uv)"
	@echo "  start-analysis       Start analysis app"
	@echo "  start-calibration    Start calibration app"
	@echo "  clean-venv           Remove .venv"

setup-env-mac:
	# Ensure Python
	@if ! command -v python3 >/dev/null 2>&1 && ! command -v python >/dev/null 2>&1; then \
		echo "[INFO] Python not found. Attempting to install via Homebrew..."; \
		if command -v brew >/dev/null 2>&1; then \
			brew update && brew install python || { echo "[ERROR] Failed to install Python via Homebrew"; exit 1; }; \
		else \
			echo "[ERROR] Homebrew not found. Install Python 3 first (https://python.org or brew)."; exit 1; \
		fi; \
	fi
	# Ensure uv
	@if ! command -v uv >/dev/null 2>&1; then \
		echo "[INFO] uv not found. Attempting to install..."; \
		if command -v brew >/dev/null 2>&1; then \
			brew install uv || true; \
		fi; \
		if ! command -v uv >/dev/null 2>&1; then \
			curl -fsSL https://astral.sh/uv/install.sh | sh || { echo "[ERROR] Failed to install uv"; exit 1; }; \
		fi; \
	fi
	uv venv .venv
	# Bootstrap pip if missing in the new venv
	@if ! .venv/bin/python -c "import pip" >/dev/null 2>&1; then \
		.venv/bin/python -m ensurepip --upgrade || .venv/bin/python -m ensurepip --default-pip || true; \
	fi
	.venv/bin/python -m pip install --upgrade pip setuptools wheel || true
	.venv/bin/python -m pip install $(DEPS)
	@echo "\nDone. Activate with: source .venv/bin/activate"

setup-env-windows:
	# Ensure Python
	@if ! command -v py >/dev/null 2>&1 && ! command -v python >/dev/null 2>&1 && ! command -v python3 >/dev/null 2>&1; then \
		echo "[INFO] Python not found. Attempting to install..."; \
		if command -v choco >/dev/null 2>&1; then \
			choco install -y python || true; \
		fi; \
		if ! command -v py >/dev/null 2>&1 && ! command -v python >/dev/null 2>&1 && ! command -v python3 >/dev/null 2>&1; then \
			if command -v winget >/dev/null 2>&1; then \
				winget install -e --id Python.Python -h || true; \
			fi; \
		fi; \
		if ! command -v py >/dev/null 2>&1 && ! command -v python >/dev/null 2>&1 && ! command -v python3 >/dev/null 2>&1; then \
			echo "[ERROR] Failed to install Python automatically. Please install Python 3 manually."; exit 1; \
		fi; \
	fi
	# Ensure uv
	@if ! command -v uv >/dev/null 2>&1; then \
		echo "[INFO] uv not found. Attempting to install via PowerShell..."; \
		powershell -NoProfile -Command "(Invoke-WebRequest -Uri https://astral.sh/uv/install.ps1 -UseBasicParsing).Content | powershell -" || true; \
		if ! command -v uv >/dev/null 2>&1; then \
			echo "[ERROR] Failed to install uv automatically. Install it manually and retry."; exit 1; \
		fi; \
	fi
	uv venv .venv
	# Bootstrap pip if missing in the new venv
	@if ! .venv\\Scripts\\python.exe -c "import pip" >/dev/null 2>&1; then \
		.venv\\Scripts\\python.exe -m ensurepip --upgrade || .venv\\Scripts\\python.exe -m ensurepip --default-pip || true; \
	fi
	.venv\\Scripts\\python.exe -m pip install --upgrade pip setuptools wheel || true
	.venv\\Scripts\\python.exe -m pip install $(DEPS)
	@echo "\nDone. Activate with: .venv\\Scripts\\activate"

start: start-analysis

start-analysis:
	@if command -v uv >/dev/null 2>&1; then \
		uv run python analysis_program_v1.py; \
	elif [ -x ".venv/bin/python" ]; then \
		.venv/bin/python analysis_program_v1.py; \
	elif [ -x ".venv\\Scripts\\python.exe" ]; then \
		.venv\\Scripts\\python.exe analysis_program_v1.py; \
	else \
		python analysis_program_v1.py; \
	fi

start-calibration:
	@if command -v uv >/dev/null 2>&1; then \
		uv run python calibration_program_v1.py; \
	elif [ -x ".venv/bin/python" ]; then \
		.venv/bin/python calibration_program_v1.py; \
	elif [ -x ".venv\\Scripts\\python.exe" ]; then \
		.venv\\Scripts\\python.exe calibration_program_v1.py; \
	else \
		python calibration_program_v1.py; \
	fi

clean-venv:
	rm -rf .venv

