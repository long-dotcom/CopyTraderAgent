# CopyTraderAgent

[English](README.md) | [中文](README.zh-CN.md) | [日本語](README.ja.md)

CopyTraderAgent는 MetaTrader 5용 Windows 데스크톱 카피 트레이딩 관리자입니다.

하나의 마스터 계정과 여러 자식 계정을 지원합니다. 마스터 측은 같은 컴퓨터의 로컬 자식 터미널로 직접 복사하거나, Redis를 통해 거래 이벤트를 게시하여 다른 컴퓨터의 자식 터미널이 독립적으로 실행하도록 할 수 있습니다.

> 이 프로젝트는 자동화 연구와 운영 도구 용도이며 투자 조언이 아닙니다. 사용에 따른 책임은 사용자에게 있으며, 실계좌 자금으로 사용하기 전에 데모 계좌에서 충분히 테스트하세요.

## 기능

- MT5만 지원합니다. MT4는 지원하지 않습니다.
- 하나의 마스터 계정과 여러 자식 계정.
- 로컬 모드: 마스터 터미널과 자식 터미널이 같은 컴퓨터에서 실행됩니다.
- Redis 모드: 마스터가 거래 이벤트를 게시하고 자식 실행기가 이를 소비하여 실행합니다.
- 시작 이후의 새 변경만 복사합니다. 기존 과거 포지션과 주문은 백필하지 않습니다.
- 시장가 포지션, 부분 청산, 전체 청산, SL/TP 업데이트, 예약 주문, 예약 주문 업데이트, 예약 주문 삭제를 지원합니다.
- 자식 계정별 로트 배율.
- 자식 계정별 심볼 매핑.
- 엄격한 심볼 매핑: 매핑되지 않은 심볼은 무시됩니다.
- 선택적 마스터 Magic 필터.
- 자식 계정별 Magic, 슬리피지, Comment 템플릿.
- 활성화된 자식 계정은 Comment 템플릿이 필수이며 `{master_ticket}`를 포함해야 합니다. `COPY:{master_ticket}`를 권장합니다.
- 자식 실행 실패는 재시도되며 다른 자식 계정을 차단하지 않습니다.
- GUI 설정, 로그, 단일 exe 빌드 흐름을 제공합니다.
- GUI는 중국어와 영어 표시를 지원합니다.

## 실행 모드

```text
local             마스터 터미널 -> 로컬 자식 터미널
master_publisher  마스터 터미널 -> Redis 이벤트 스트림
child_executor    Redis 이벤트 스트림 -> 로컬 자식 터미널
```

Redis 모드에서는 마스터 측이 원시 거래 이벤트만 게시합니다. 로트 배율, 심볼 매핑, Magic, 슬리피지, Comment 템플릿 같은 자식 측 설정은 자식 실행기 컴퓨터에서 구성합니다.

기본 Redis Stream:

```text
copytrader:events
copytrader:results
```

## 복사 규칙

로트 계산:

```text
child_lot = master_lot * child_multiplier
```

결과는 자식 심볼의 최소 로트와 볼륨 스텝에 따라 올림 처리됩니다.

심볼 매핑은 엄격합니다. 예:

```text
XAUUSD=XAUUSD
EURUSD=EURUSDm
```

마스터가 `GBPUSD`를 열었지만 자식 계정에 `GBPUSD=...` 매핑이 없으면 해당 거래는 건너뜁니다.

Comment 템플릿은 마스터/자식 포지션을 안정적으로 연결하기 위한 필수 항목입니다. 권장 예:

```text
COPY:{master_ticket}
```

설정하면 `{master_ticket}`는 마스터 포지션 또는 주문 ticket으로 치환됩니다.

## 개발 실행

```powershell
cd D:\codex\CopyTraderAgent
python -m pip install -r requirements.txt
.\scripts\run_manager.ps1
```

## 빌드

```powershell
cd D:\codex\CopyTraderAgent
.\scripts\build_exe.ps1 -Clean
```

출력:

```text
dist\CopyTraderAgent.exe
dist\copy_trader_config.json
```

실행:

```text
dist\CopyTraderAgent.exe
```

`CopyTraderAgent.exe`에는 GUI와 백그라운드 엔진 진입점이 모두 포함됩니다.

## 설정

GUI는 설정을 다음 파일에 저장합니다.

```text
copy_trader_config.json
```

오픈소스 사용 시에는 `copy_trader_config.example.json`을 커밋하고 실제 로컬 `copy_trader_config.json`은 Git에서 제외하세요. 실제 파일에는 로컬 MT5 경로, Redis 엔드포인트, 계정별 설정이 포함될 수 있습니다.

주요 설정:

- 실행 모드
- UI 언어(`zh` 또는 `en`)
- Redis URL
- Redis 이벤트 Stream
- Redis 결과 Stream
- 자식 실행기 시작 Stream ID
- 마스터 MT5 터미널 경로
- 마스터 Magic 필터
- 자식 MT5 터미널 경로
- 자식 로트 배율
- 자식 Magic
- 자식 슬리피지
- 자식 Comment 템플릿
- 자식 심볼 매핑
- 폴링 간격
- 재시도 횟수
- 재시도 간격
- GUI 로그 최대 보관 줄 수
- Redis Stream 최대 보관 항목 수
- 자식 계정 메모리 오류 목록 최대 보관 항목 수

## 요구 사항

- Windows
- 개발 실행에는 Python 3.10+
- 로컬에 MetaTrader 5 터미널 설치
- 분산 마스터/자식 모드에는 Redis
- 독립 실행 exe 빌드에는 PyInstaller

## 라이선스

MIT License. 자세한 내용은 [LICENSE](LICENSE)를 참조하세요.
