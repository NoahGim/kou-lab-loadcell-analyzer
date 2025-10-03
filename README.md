## Analysis and Calibration Program

로드셀 시스템을 위한 두 개의 데스크톱 프로그램(캘리브레이션, 데이터 로깅/분석)을 제공합니다. macOS와 Windows 모두에서 동작하며, GitHub Actions를 통해 실행 파일로 빌드/배포할 수 있도록 설계되었습니다.

### 주요 목적
- **캘리브레이션**: 알려진 무게를 입력하고 원시(raw) 값을 수집해 선형회귀로 스케일별 보정 계수(기울기, N per raw)를 계산하여 `calibration.json`에 저장
- **분석/로깅**: 실시간 시리얼 데이터를 읽어 보정 적용, 시각화(개별/요약 그래프) 및 엑셀 내보내기

### 폴더 구조
- `analysis_program_v1.py`: 데이터 로깅/시각화 GUI
- `calibration_program_v1.py`: 캘리브레이션 GUI
- `calibration.json`: 스케일별 보정 계수 저장 파일(자동 생성/갱신)
- `COMport.json`: 시리얼 포트 설정 파일(예: {"port": "COM3"} 또는 {"port": "/dev/tty.usbserial-XXXXX"})

### 동작 개요
- **시리얼 포맷**: 각 라인은 `scale{1..8}:<raw_value>` 형식(예: `scale1:123.45`).
- **캘리브레이션 흐름** (`calibration_program_v1.py`)
  - 무게[g] 입력 → 힘[N] 변환(중력 가속도 9.81 사용) → 해당 스케일 원시값 다회 샘플링 → 2σ 이상치 제거 → 평균 원시값과 힘[N]으로 선형회귀 → 기울기 저장
  - 그래프: 산점도 + 회귀선, 필요 시 신뢰구간(95%) 시각화
- **분석/로깅 흐름** (`analysis_program_v1.py`)
  - 수집 스레드(시리얼)와 처리 스레드(큐) 분리 → 보정 적용(캘리브레이션) → Tare(영점) 보정 → 개별 스케일 그래프와 X/Y 요약 그래프 업데이트
  - 엑셀 내보내기: 시계열 데이터, 방향 매핑, 캘리브레이션, Tare 값을 시트로 저장

### 플랫폼/포트 안내 (macOS/Windows)
- 기본 Baudrate: 9600
- Windows 예시 포트: `COM3`, `COM4`, ...
- macOS 예시 포트: `/dev/tty.usbserial-XXXX`, `/dev/tty.usbmodemXXXX`
- 포트 변경은 GUI의 "Change Port" 버튼 또는 `COMport.json` 편집으로 가능하도록 설계합니다. 초기 실행 시 포트가 없으면 선택 다이얼로그가 표시되도록 구성합니다.

### uv 기반 환경 설정(권장)
- uv 설치: macOS/Homebrew 또는 Windows(스크립트) 중 하나로 설치하세요.
```bash
# macOS (Homebrew)
brew install uv

# Windows (PowerShell)
(Invoke-WebRequest -Uri https://astral.sh/uv/install.ps1 -UseBasicParsing).Content | powershell -
```
- 프로젝트 의존성 설치 및 실행
```bash
# 의존성 설치
uv pip install --system pyserial numpy scipy matplotlib pandas openpyxl

# 또는 가상환경을 uv로 생성/활성화 후 설치
uv venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows
.venv\Scripts\activate
uv pip install pyserial numpy scipy matplotlib pandas openpyxl

# 실행
uv run python calibration_program_v1.py
uv run python analysis_program_v1.py
```

### 설치(대안: pip)
```bash
# 가상환경 권장
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

pip install pyserial numpy scipy matplotlib pandas openpyxl
```

### 실행 방법
```bash
# 캘리브레이션
python calibration_program_v1.py

# 데이터 로깅/분석
python analysis_program_v1.py
```

### OS별 포트 설정 빠른 가이드
- `COMport.json` 파일을 열어 `port` 값을 설정하세요.
  - Windows 예시:
```json
{ "port": "COM3" }
```
  - macOS 예시:
```json
{ "port": "/dev/tty.usbserial-ABCD1234" }
```

### 설정 파일
- `calibration.json`: 캘리브레이션 결과가 `{ "scale1": <slope>, ..., "scale8": <slope> }` 형태로 저장됩니다. 없으면 자동 생성됩니다.
- `COMport.json`: 포트 설정. 예시:
```json
{
  "port": "COM3"
}
```
macOS에서는 다음과 같이 설정할 수 있습니다:
```json
{
  "port": "/dev/tty.usbserial-ABCD1234"
}
```

### 엑셀 내보내기(분석 프로그램)
- 메뉴에서 Export Data 실행 시, 다음 시트가 포함됩니다:
  - Data: 스케일별 시계열 데이터 + 타임스탬프
  - Direction Mapping: 스케일→방향 매핑(`x`, `y`, `-x`, `-y` 등)
  - Calibration: 현재 보정 계수 스냅샷
  - Tare Values: 각 스케일의 현재 Tare(영점) 값

### 빌드/배포(실행 파일) - GitHub Actions
GitHub Actions에서 macOS/Windows 매트릭스로 PyInstaller를 사용해 실행 파일을 생성하고, 아티팩트를 업로드(또는 릴리스)합니다.

예시 워크플로우(`.github/workflows/build.yml`):
```yaml
name: Build executables
on:
  push:
    branches: [ main ]
  workflow_dispatch:

jobs:
  build:
    strategy:
      matrix:
        os: [windows-latest, macos-latest]
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install pyinstaller pyserial numpy scipy matplotlib pandas openpyxl
      - name: Build Calibration app
        run: |
          pyinstaller --noconfirm --onefile --name CalibrationApp calibration_program_v1.py
      - name: Build Analysis app
        run: |
          pyinstaller --noconfirm --onefile --name AnalysisApp analysis_program_v1.py
      - name: Upload artifacts
        uses: actions/upload-artifact@v4
        with:
          name: ${{ runner.os }}-executables
          path: |
            dist/CalibrationApp*
            dist/AnalysisApp*
```

메모:
- macOS에서 처음 실행 시 보안 정책으로 인해 차단될 수 있습니다. 우클릭 → 열기(또는 터미널에서 `xattr -dr com.apple.quarantine <app>` 적용)로 해결합니다.
- 고급 최적화가 필요하면 Nuitka/Briefcase 등을 고려할 수 있습니다.

### 알려진 사항 및 향후 정비
- 포트 설정 파일은 `COMport.json`으로 통일 예정이며, 실행 중 포트 변경 UI를 두 프로그램 모두에 완비할 계획입니다.
- 캘리브레이션의 신뢰구간 계산은 잔차 분산 기반으로 개선 예정입니다.
- macOS 포트 자동 검색(예: `serial.tools.list_ports`)을 통해 최초 실행 시 선택 다이얼로그 제공 예정입니다.

### 라이선스/기여
- 내부 프로젝트 기준에 따릅니다. 이 저장소에 이슈/PR을 통해 개선 제안을 환영합니다.

### Makefile 사용법
- uv 기반 환경 설정과 실행을 간편 명령으로 제공합니다. Windows에서는 `make` 사용을 위해 Git Bash 또는 `choco install make`가 필요할 수 있습니다.

```bash
# macOS: uv로 가상환경 생성 및 의존성 설치
make setup-env-mac

# Windows: uv로 가상환경 생성 및 의존성 설치
make setup-env-windows

# 기본 실행(analysis 프로그램, uv가 있으면 uv run 사용)
make start

# 개별 실행
make start-analysis
make start-calibration

# 가상환경 삭제
make clean-venv
```

메모:
- `setup-env-*` 타깃은 uv를 요구합니다. uv 설치 후 사용하세요.
- 실행 타깃은 uv가 없을 경우 `.venv`의 파이썬 또는 시스템 `python`으로 자동 대체합니다.
