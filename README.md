# Whales Union

로컬 PC에서 오프라인으로 수식·기호 연산과 시각화를 수행하는 수학 노트북 애플리케이션. Mathematica의 커널·작업 환경을 설계 참조로 삼고, WolframAlpha식 자연어 질의는 후속 확장으로 개발한다.

## Windows 앱

| 버전 | 상태 | 내려받기 |
|---|---|---|
| **v0.6.0** | 최신 공개판 · 시각화와 그래프 합성 | [Setup.exe](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.6.0/Whales-Union-v0.6.0-windows-x64-Setup.exe) · [포터블 ZIP](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.6.0/Whales-Union-v0.6.0-windows-x64.zip) · [SHA-256](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.6.0/Whales-Union-v0.6.0-windows-x64-SHA256.txt) |
| v0.5.0 | 이전판 · 해 재사용과 고계 미분 | [Setup.exe](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.5.0/Whales-Union-v0.5.0-windows-x64-Setup.exe) · [포터블 ZIP](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.5.0/Whales-Union-v0.5.0-windows-x64.zip) · [SHA-256](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.5.0/Whales-Union-v0.5.0-windows-x64-SHA256.txt) |
| v0.4.3 | 이전판 · Mathematica 가져오기 개선 | [Setup.exe](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.3/Whales-Union-v0.4.3-windows-x64-Setup.exe) · [포터블 ZIP](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.3/Whales-Union-v0.4.3-windows-x64.zip) · [SHA-256](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.3/Whales-Union-v0.4.3-windows-x64-SHA256.txt) |
| v0.4.2 | 이전판 · MATLAB 원문 읽기 | [Setup.exe](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.2/Whales-Union-v0.4.2-windows-x64-Setup.exe) · [포터블 ZIP](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.2/Whales-Union-v0.4.2-windows-x64.zip) · [SHA-256](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.2/Whales-Union-v0.4.2-windows-x64-SHA256.txt) |
| v0.4.1 | 이전판 · Mathematica 저장 출력 | [Setup.exe](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.1/Whales-Union-v0.4.1-windows-x64-Setup.exe) · [포터블 ZIP](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.1/Whales-Union-v0.4.1-windows-x64.zip) · [SHA-256](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.1/Whales-Union-v0.4.1-windows-x64-SHA256.txt) |
| v0.4.0 | 이전판 · `.nb`·`.m` 열기 및 저장 | [Setup.exe](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.0/Whales-Union-v0.4.0-windows-x64-Setup.exe) · [포터블 ZIP](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.0/Whales-Union-v0.4.0-windows-x64.zip) · [SHA-256](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.4.0/Whales-Union-v0.4.0-windows-x64-SHA256.txt) |
| v0.3.0 | 이전판 | [Setup.exe](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.3.0/Whales-Union-v0.3.0-windows-x64-Setup.exe) · [포터블 ZIP](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.3.0/Whales-Union-v0.3.0-windows-x64.zip) · [SHA-256](https://github.com/Ssecsecyee/Whales-Union/releases/download/v0.3.0/Whales-Union-v0.3.0-windows-x64-SHA256.txt) |

[전체 공개 버전과 변경 내역](https://github.com/Ssecsecyee/Whales-Union/releases)

Windows x64 설치 파일 `Whales-Union-v<버전>-windows-x64-Setup.exe`를 실행하고 시작 메뉴에서 **Whales Union**을 연다. 설치 없이 실행하려면 포터블 ZIP을 풀고 `Whales Union.exe`를 실행한다. 설치판 제거는 Windows 설정의 **설치된 앱**에서 할 수 있다.

도움말에 있는 `graphs.wun` 또는 `session-graphs.wun` 예제를 열고 `Ctrl+Shift+Enter`를 누르면 계산과 그래프를 시험할 수 있다. [노트북 사용 안내](doc/ui.md)와 [Windows 패키징 절차](doc/development.md#windows-x64-데스크톱-패키징)를 참고한다.

## 시작하기

개발 환경 설치, 빌드 및 검증 명령은 [개발 운영 규칙](doc/development.md#빌드와-검증)을 참고한다. `wu_expand`는 다항식을 전개하고, `wu_collect`는 이미 전개된 다항식의 동류항 정리 과정을, `wu_steps`는 거듭제곱과 분배법칙부터 동류항 정리까지의 풀이 과정을 출력한다. `wu_factor`는 단변수 2차 이하 다항식의 인수분해를, `wu_solve`는 실수 범위의 일차·이차 방정식 풀이를 제공한다. `wu_diff`와 `wu_integrate`는 지원하는 실수 함수의 단계별 미분과 부정적분을 수행하고, `wu_definite`는 검증된 유한 구간의 정적분을 계산한다.

Windows Debug 빌드 후 프로젝트 루트에서 실행하는 예시다.

```powershell
.\build\windows-debug\core\wu_expand.exe '(x+1)^2'
# 1 + 2*x + x^2
.\build\windows-debug\rules\wu_collect.exe '3*x*y+2*y*x'
# 3*x*y+2*y*x -> 3*x*y+2*x*y -> (3+2)*x*y -> 5*x*y
.\build\windows-debug\rules\wu_steps.exe '(x+1)^2'
.\build\windows-debug\rules\wu_factor.exe 'x^2+5*x+6'
.\build\windows-debug\rules\wu_solve.exe 'x^2-2=0'
.\build\windows-debug\rules\wu_diff.exe 'sin(x^2)'
.\build\windows-debug\rules\wu_integrate.exe '2*x*cos(x^2)'
.\build\windows-debug\rules\wu_definite.exe 'sin(x)' '0' 'pi'
```

## Python 연산 API

공유 라이브러리를 빌드한 후 `bindings/python`을 `PYTHONPATH`에 추가해 공통 연산 API를 사용할 수 있다.

```python
from whales_union import Engine, Operation

result = Engine().execute(Operation.DEFINITE_INTEGRAL, "sin(x)", lower="0", upper="pi")
print(result.expression)  # 2
```

## 문서

- [아키텍처 및 개발 범위](doc/architecture.md)
- [초기 대수식 문법 및 전개 명세](doc/math-spec.md)
- [PM 총괄 관리, 담당 및 작업 계획](doc/pm.md)
- [개발 환경, 빌드, Git 및 문서 운영](doc/development.md)
- [담당별 Codex 작업 및 보고 지침](AGENTS.md)

공개 저장소의 라이선스는 아직 선정 전이다.
