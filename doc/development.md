# 개발 운영 규칙

## 빌드와 검증

CMake 3.25 이상, Ninja, Git 및 C/C++ 컴파일러가 필요하다. CMake는 고정된 SymEngine 소스를 가져와 정적 라이브러리로 빌드하고 `wu_core`, `wu_rules`, `wu_api` 공유 라이브러리, CLI 및 회귀 테스트 타깃을 구성한다.

| 환경 | 도구 |
|---|---|
| Windows | Visual Studio의 MSVC x64/x86, CMake, Ninja, Windows SDK |
| Linux | WSL2 또는 Docker, GCC/Clang, CMake, Ninja |
| 패키지 | Boost 1.83.0 헤더, CMake 패키지 구성 또는 명시적 헤더 경로 |

### Windows 네이티브 빌드

Windows에서는 x64 Native Tools Command Prompt 또는 동일한 MSVC 개발 환경에서 실행한다. [Boost 1.83.0 공식 배포본](https://archives.boost.io/release/1.83.0/source/)의 전체 헤더를 압축 해제한다. `boost_1_83_0.7z`의 SHA-256은 `22ee9dcf3f1fb58f585772f70c69113a4077b92adeac58b643b3543b78633a16`이다.

아래 예시는 프로젝트 루트에서 PowerShell을 사용하며, `boost_1_83_0` 디렉터리가 `build/dependencies/`에 있다고 가정한다. 이미 준비된 헤더를 사용할 때는 `$boostInclude`를 `boost/version.hpp`를 포함하는 부모 디렉터리의 절대 경로로 지정한다.

```powershell
$boostInclude = Join-Path $PWD.Path 'build/dependencies/boost_1_83_0'
cmake --preset windows-debug "-DWU_BOOST_INCLUDE_DIR=$boostInclude"
cmake --build --preset windows-debug --parallel 2
ctest --preset windows-debug
```

SymEngine은 Boost.Multiprecision과 Random의 헤더를 사용하므로 Boost 바이너리 빌드는 필요하지 않다. `WU_BOOST_INCLUDE_DIR`을 설정하면 CMake가 `boost/version.hpp`의 버전 번호 `108300`을 검사한다. 이미 설치된 정식 Boost CMake 패키지를 사용하려면 해당 옵션 대신 `-DCMAKE_PREFIX_PATH=<Boost 설치 경로>`를 설정한다. vcpkg의 `2023.10.19` 기준 커밋 `8eb57355a4ffb410a2e94c07b4dca2dffbee8e50`에도 Boost 1.83.0 `boost-multiprecision` 포트가 있다. 이 버전의 vcpkg는 이전 FindBoost 연동을 사용하므로 설치된 `include/`를 명시적 헤더 경로로 전달할 수 있다.

### WSL2/Linux 네이티브 빌드

Ubuntu 24.04에서는 `sudo apt-get install build-essential cmake ninja-build git libboost1.83-dev python3`로 필요한 도구, Boost 헤더 및 Python 연결 검증 환경을 설치한다. Linux에서는 다음을 실행한다.

```bash
cmake --preset linux-debug
cmake --build --preset linux-debug --parallel 2
ctest --preset linux-debug
```

릴리스 구성은 각각 `windows-release`, `linux-release`에 정의한다. 테스트 프리셋은 등록된 테스트가 없으면 실패하도록 설정한다. 라이브러리 빌드와 실제 제품 테스트는 별도로 검증한다.

빌드 생성물은 `build/` 아래에서 관리한다. CMake 빌드 규칙은 `CMakeLists.txt`와 `CMakePresets.json`을 단일 기준으로 사용한다. 개발 환경마다 다른 로컬 경로는 `CMakeUserPresets.json`을 사용한다.

`cmake/WhalesUnionSymEngine.cmake`는 코어 등록 전에 `wu_symengine` 인터페이스 타깃을 제공한다. 코어는 `target_link_libraries(<core-target> PRIVATE wu_symengine)`으로 연결한다. 공개 헤더가 SymEngine 타입을 노출하면 연결 범위를 `PUBLIC`으로 설정한다. `wu_symengine`은 실제 정적 라이브러리와 일반·생성 헤더, Boost 헤더 경로를 전달한다.

최초 구성 시 CMake FetchContent가 고정 커밋의 SymEngine을 가져온다. 오프라인 빌드에는 검증된 동일 커밋의 기존 원본을 `-DFETCHCONTENT_SOURCE_DIR_SYMENGINE=<경로>`로 지정한다. 원본을 변경하지 않고 빌드 출력은 프로젝트 `build/`에 둔다.

정확도 테스트는 `expansion.correctness`, `like_terms.correctness`, `expansion_steps.correctness`, `factor.correctness`, `equation.correctness`, `derivative.correctness`, `integral.correctness`, `definite_integral.correctness` CTest 타깃으로 실행한다. `api.correctness`는 C ABI를 검증하고 `api.python`은 Python 3 인터프리터가 발견된 경우 등록한다. 전체 API 검증에서는 필요에 따라 CMake 구성에 `-DPython3_EXECUTABLE=<Python 경로>`를 지정한다. GitHub CI 연동은 WU-01 및 WU-04의 후속 작업이다.

외부 라이브러리의 원본 소스 조사, PoC 및 채택 절차는 [third_party 운영 규칙](../third_party/README.md)을 따른다.

### Docker 기반 Linux 개발 (Windows)

Docker Desktop을 Linux 컨테이너 모드로 실행한다. 프로젝트 또는 작업 Worktree의 루트에서 PowerShell로 다음 명령을 실행한다.

```powershell
docker build --tag whales-union-dev docker
docker run --rm --mount "type=bind,source=$($PWD.Path),target=/workspace" whales-union-dev bash -c "cmake --preset linux-debug && cmake --build --preset linux-debug --parallel 2"
```

개발 이미지는 Ubuntu 24.04 LTS와 GCC, CMake, Ninja, Git, Boost 1.83.0 헤더 및 Python 3을 사용한다. 이미지 빌드에는 최초 이미지 및 패키지 다운로드를 위한 인터넷 연결이 필요하다. `docker/`만 이미지의 빌드 컨텍스트로 사용하며, 실행 시 프로젝트를 `/workspace`에 마운트한다. 빌드 결과는 호스트의 `build/linux-debug/`에 저장된다. 동일 Worktree에서 WSL2와 Docker를 전환할 때는 `cmake --preset linux-debug --fresh`로 CMake 캐시를 다시 생성한다.

위 명령으로 CMake 구성과 네이티브 라이브러리 빌드를 검증한다. 기존 SymEngine 원본을 사용하려면 다음과 같이 경로를 지정한다. `$symengineSource`는 채택한 커밋으로 체크아웃된 원본의 절대 경로다. 앞서 다운로드된 소스를 다시 가져오도록 전환할 때는 `-U FETCHCONTENT_SOURCE_DIR_SYMENGINE` 옵션을 구성 명령에 전달한다.

```powershell
docker run --rm --network none --mount "type=bind,source=$($PWD.Path),target=/workspace" --mount "type=bind,source=$symengineSource,target=/symengine-source,readonly" whales-union-dev bash -c "cmake --preset linux-debug -DFETCHCONTENT_SOURCE_DIR_SYMENGINE=/symengine-source && cmake --build --preset linux-debug --parallel 2"
```

빌드한 엔진의 정확도는 다음 명령으로 검증한다.

```powershell
docker run --rm --mount "type=bind,source=$($PWD.Path),target=/workspace" whales-union-dev ctest --preset linux-debug
```

CTest는 등록된 회귀 검증에 실패하거나 테스트가 등록되어 있지 않으면 실패 상태를 반환한다.

### 연산 시간 및 메모리 벤치마크

Release 구성에서 `wu_benchmark`를 사용한다. `--list`는 대표 입력 목록을, `--case <이름>`은 한 입력의 측정값을 반환한다. `--iterations <횟수>`로 기본 반복 횟수를 변경할 수 있다. Windows Release 빌드의 예시는 다음과 같다.

```powershell
.\build\windows-release\benchmarks\wu_benchmark.exe --list
.\build\windows-release\benchmarks\wu_benchmark.exe --case factor_integer
.\build\windows-release\benchmarks\wu_benchmark.exe --case equation_radical
```

Linux에서는 같은 Release 구성을 빌드한 뒤 `./build/linux-release/benchmarks/wu_benchmark --case factor_integer` 형식으로 실행한다. 한 번의 준비 호출 이후 실제 API 호출·결과 확인·해제까지의 실행 시간 중앙값과 95백분위(마이크로초), 입력 크기·항수 또는 차수, 반복 횟수를 TSV로 출력한다. 메모리는 Windows PeakWorkingSetSize 또는 Linux ru_maxrss를 바이트로 환산한 프로세스 최대 상주 메모리다. 입력별 비교는 `--case`를 각기 새 프로세스에서 실행하며, 출력 파일은 `build/` 또는 Git에서 제외된 `benchmarks/results/`에 보관한다.

### 공통 C API 및 Python 브릿지

일반 CMake 프리셋 빌드에는 `wu_api` 공유 라이브러리 타깃이 포함된다. Windows의 `build/windows-release/api/whales_union_api.dll`과 Linux의 `build/linux-release/api/libwhales_union_api.so`가 Release 산출물이다. ABI 선언과 소유권 계약은 [C API 헤더](../api/include/whales_union/api.h)를 확인한다.

Python 브릿지는 Python 3.10 이상의 표준 라이브러리 `ctypes`를 사용한다. 프로젝트 루트에서 다음 명령으로 연결을 확인할 수 있다.

```powershell
$env:PYTHONPATH = Join-Path $PWD.Path 'bindings/python'
python -c "from whales_union import Engine, Operation; print(Engine().execute(Operation.DIFFERENTIATE_STEPS, 'sin(x^2)').expression)"
```

Linux에서는 `PYTHONPATH=bindings/python python3 -c 'from whales_union import Engine, Operation; print(Engine().execute(Operation.DIFFERENTIATE_STEPS, "sin(x^2)").expression)'`을 실행한다. `Engine()`은 패키지 인접 위치 및 CMake 프리셋 출력에서 라이브러리를 찾으며, 다른 위치는 `Engine(library_path=...)` 또는 `WHALES_UNION_LIBRARY`로 지정할 수 있다. `Result`에는 상태, 수식, 오류, 단계별 풀이, 조건, 근, 정적분의 원시함수 및 끝점 값이 포함된다.

### Windows x64 데스크톱 패키징

Windows x64 [CPython 3.14](https://docs.python.org/3.14/using/windows.html)와 Release 빌드의 `whales_union_api.dll`을 사용한다. CPython에서 만든 격리된 가상환경에 [패키징 의존성](../tools/windows-requirements.txt)을 설치한 뒤 저장소 루트에서 실행한다. 아래 라이선스 파일 경로를 실제 사용한 배포본에 맞게 지정한다.

```powershell
python -m venv build/windows-bundle-venv
$buildPython = 'build/windows-bundle-venv/Scripts/python.exe'
& $buildPython -m pip install -r tools/windows-requirements.txt
& $buildPython tools/build_windows.py --dll build/windows-release/api/whales_union_api.dll `
    --symengine-license 'C:\path\to\symengine\LICENSE' `
    --boost-license 'C:\path\to\boost\LICENSE_1_0.txt'
```

Python 배포본의 라이선스 파일명이 다르면 `--python-license`로 지정한다. 빌드 결과는 `dist/Whales-Union-v<버전>-windows-x64.zip`이다. 압축을 풀고 `Whales Union.exe`를 실행한다. 실행 파일에는 `ui/assets/icons/whales-union.ico`가 내장된다. 함께 포함된 `_internal` 폴더에는 Python, Qt, Matplotlib, 글꼴과 연산 DLL 및 `assets/`의 브랜드 자산과 아이콘이 들어 있다. 소스, 개발 환경 및 Docker 없이 실행할 수 있다.

설치 파일은 [Inno Setup](https://jrsoftware.org/isdl.php) 6.7.4로 같은 ZIP에서 만든다. 압축 해제한 실행 파일 버전과 `VERSION`이 일치해야 한다.

```powershell
& $buildPython -B tools/build_setup.py --iscc 'C:\path\to\ISCC.exe'
```

`dist/`에 `Whales-Union-v<버전>-windows-x64-Setup.exe`와 설치 파일·ZIP의 `SHA256.txt`가 생성된다. 설치판은 현재 사용자 폴더에 배치하고 시작 메뉴 바로가기와 Windows 설치된 앱 항목을 등록한다. 설치와 제거는 영문·한국어 설치 화면에서 가능하다. 같은 후보로 별도 오프라인 Windows에서 설치·실행·제거, 저장 문서 보존과 ZIP 실행을 확인한다.

`VERSION`은 앱 파일 버전과 배포 ZIP 이름에 사용한다. 릴리스 검증 뒤 동일 소스 커밋에 `v<버전>` 태그를 부여한다. 배포 후보는 별도 `release/<버전>` 브랜치에서 관리할 수 있다. 테스트 시 ZIP을 다른 폴더에 풀고 외부 Python 및 연산 DLL 경로 없이 앱 실행, 수식 계산, 그래프 표시, 문서 저장·열기를 확인한다.

## Git 운영

| 브랜치 | 용도 |
|---|---|
| `main` | 마지막 공개 버전의 제품 코드와 프로젝트 관리 문서 |
| `release/v<다음 버전>` | 해당 버전의 개발·배포 후보와 `VERSION` |
| `feature/v<대상 버전>/<작업명>` | 해당 버전의 기능 개발 |
| `fix/v<대상 버전>/<작업명>` | 해당 버전의 오류 수정 |
| `qa/<검증명>` | 배포 인수, 환경 재현 및 회귀 검증 |
| `research/<작업명>` | 기술 검증 및 PoC |

PM은 착수 전에 대상 버전을 지정한다. 각 업데이트는 대상 `release/v<버전>` 브랜치에서 독립 작업 브랜치를 만들고 검증 후 같은 버전에 통합한다. 공개판의 패치와 다음 기능판은 각자의 배포 브랜치와 산출물로 관리하며, 공통 수정은 적용할 각 버전에서 별도로 검증한다. `main`의 제품 코드는 공개 승인 시 갱신한다. 검증한 소스에 `v<버전>` 태그를 붙이고 해당 버전 파일을 공개한다. 기존 공개 태그와 파일은 보존한다.

공개 시 `VERSION`, GitHub 릴리스 제목과 태그, Setup·ZIP·체크섬 파일명의 버전을 일치시킨다. 새 버전이 공개되면 [README의 Windows 앱 표](../README.md#windows-앱)를 갱신한다. 이전 버전의 설치 파일과 변경 내역은 [GitHub Releases](https://github.com/Ssecsecyee/Whales-Union/releases)에서 조회한다.

### 브랜치 및 Worktree 정리

- 버전 공개 뒤 WU-00이 완료된 작업 브랜치를 점검한다. `main`과 공개 태그·릴리스 파일은 보존한다. `release/v*`는 배포 준비나 유지보수에 쓰는 동안 유지한다. 종료할 때는 대응 태그, 공개 산출물과 브랜치에만 있는 기록을 먼저 확인한다.
- `feature/*`와 `fix/*`는 대상 브랜치에 통합되고 담당 작업이 끝나면 정리한다. 원격 상태를 갱신한 뒤 로컬과 원격의 브랜치 끝을 각각 확인한다. 일반 병합은 대상 브랜치의 커밋 이력으로 확인하고, 스쿼시·체리픽은 변경 내용과 통합 커밋을 대조한다. 반영 여부가 불명확한 변경은 보존한다.
- 연결된 Worktree는 담당 채팅의 사용 여부와 미커밋·미추적·무시 파일을 확인한다. 사용 중이거나 보존할 파일이 있거나 상태가 확인되지 않으면 Worktree와 브랜치를 유지한다. 정리 가능한 Worktree는 Git의 일반 제거 절차를 사용한다.
- `qa/*`와 `research/*`는 재사용 코드, 재현 절차, 검증 링크가 보존됐는지 확인한 뒤 정리한다. 로컬 브랜치의 일반 삭제가 거부되거나 확인한 뒤 원격 브랜치가 바뀌면 다시 검토한다. 정리 결과는 유지한 이유와 함께 채팅에 보고한다.

### 커밋 및 푸시 단위

- 각 커밋은 하나의 기능, 하나의 오류 수정 또는 응집된 문서/설정 변경을 담는다.
- 작업 시작 시 `git status --short --branch`로 기존 변경과 현재 브랜치를 확인한다.
- 커밋 전 `git diff --check`, `git diff`, `git diff --cached`를 확인하고 대상 파일만 스테이징한다.
- 변경과 직접 관련된 검증을 시행한다. 검증이 불가능한 경우 이유와 남은 검증을 보고한다.
- 독립 단위마다 커밋하고 원격 브랜치가 있는 경우 푸시한다. 원격이 없거나 푸시 실패 시 커밋 SHA와 사유를 보고한다.

커밋 형식은 `type(scope): 설명`이며 scope는 생략할 수 있다.

| 타입 | 사용 목적 |
|---|---|
| `feat` | 새 기능 |
| `fix` | 결함 수정 |
| `refactor` | 동작 유지 및 코드 개선 |
| `perf` | 성능 개선 |
| `test` | 테스트 |
| `docs` | 문서 |
| `build` | 빌드 및 의존성 |
| `ci` | CI 설정 |
| `chore` | 유지보수 |
| `revert` | 변경 복구 |

예: `feat(core): 다항식 전개 API 구현`, `fix(rules): 지수 연산 오류 수정`.

저장소에 포함된 커밋 메시지 훅은 Git 초기화 후 한 번 설정한다.

```bash
git config --local core.hooksPath .githooks
```

기존 공개 커밋을 되돌릴 때는 `git revert <commit>`을 사용한다. 기능 커밋 이력을 유지하며, 검증 완료 마일스톤에는 Git 태그를 부여한다. 강제 푸시로 공유 이력을 재작성하지 않는다.

## 공식 명령 문법 대조

### 구현 전 필수 확인

이 기준은 모든 담당의 수학 기능 확장, 명령·함수·메서드·옵션 및 오류 코드 변경에 적용한다. 첫 공개 후 업데이트와 기존 기능의 동작 수정도 같은 절차를 따른다.

1. **WU-09와 구현 담당**은 착수 전 대상 명령과 호출 형태, 옵션 이름·값, 오류 발생 조건을 한정한다. 공식 Wolfram Language Reference의 명령·옵션·메시지 항목에서 근거를 확인한다. 기존 검토 내용은 해당 버전과 적용 범위가 같을 때 출처를 확인해 재사용한다. WU 자체 기능은 해당 기술의 공식 명세·API 및 프로젝트의 연산 계약을 확인한다.
2. **기록**은 기존 명세 또는 테스트의 근거 주석에 공식 URL과 확인 절·버전·검토일, 직접 만든 최소 재현식, 기대값·정의역·부작용, WU 지원 범위와 차이를 남긴다. 참조 버전은 현행 문서와 11.3을 분리하고 문서 확인, WU 실행, Mathematica 실앱 확인을 각각 표시한다. URL 후보와 검색 요약만 있는 경우 미확인으로 둔다. 근거가 부족한 동작은 구현을 보류하고 PM에 보고한다.
3. **오류 검증**은 잘못된 입력과 정상 경계 입력을 짝지어 실행한다. 공식 메시지 이름(`Symbol::tag`)과 발생 조건, 반환값·메시지 유무, 다음 셀의 이력 영향을 대조한다. WU 표시 코드와 내부 상태는 따로 기록한다. 대응이 불분명하면 미확인, WU 고유 제약이면 자체 진단으로 표시한다. 메시지 문구는 직접 작성한다. 공식 기준 예시는 [MessageName](https://reference.wolfram.com/language/ref/MessageName.html), [Out](https://reference.wolfram.com/language/ref/Out.html)이다.
4. **통합 기준**은 WU-04의 회귀 확인과 WU-00의 근거 검토다. 담당자는 공식형 입력과 기존 WU 입력, 오류 및 저장·재열기 등 영향을 받는 동작을 시험한다. 사용자 도움말·자동완성 및 재현 테스트를 같은 변경 단위에 반영한다. 보고에는 근거 위치, 실행 결과, 검증하지 못한 버전과 차이를 명시한다. 차이가 남은 항목은 제한을 표시하고 [PM 분류 기준](ui-reference.md#10-첫-공개판-문법-호환-조사와-후속-업데이트-분류)에 따라 출시 여부를 결정한다.

### WU-09 오프라인 조사 도구

저장소 스킬 [wu-reference-review](../.agents/skills/wu-reference-review/SKILL.md)가 공식 항목의 의미를 검토한다. `tools/reference_queue.py`는 로컬 도움말·옵션·색상·범례와 [검토 기록](../tools/reference_reviews.json)을 비교한다. 공식 심볼 하나에 여러 WU 표기가 연결된다. 예를 들어 `%`와 `Out`의 이력 사용례가 한 페이지를 공유한다. 결과는 표준 출력에만 쓰며 항목 등록과 실제 검토는 구별한다.

```powershell
python -B tools/reference_queue.py --report
python -B tools/reference_queue.py
python -B tools/reference_queue.py Solve ReplaceAll ReplaceAll --form D "D[expr,{x,n}]"
python -B tools/reference_queue.py --changed PlotLegends
python -B -m unittest discover -s tools -q
```

도움말 서명·예제와 그래프 옵션의 필드·값 유형·적용 그래프 종류가 바뀌면 해당 심볼을 다시 제시한다. 이름이 같아도 새 호출 형식은 독립 검토한다. 형식은 앞뒤 공백을 제외한 표기를 비교하므로 인수 이름을 통일한다. 원격 변경과 카탈로그에 나타나지 않는 구현 변경은 담당이 `--changed`로 지정한다. `--version`은 목표 버전 차이를 표시하며 출력 링크는 현행 문서의 시작점이다. `--inventory`는 로컬 표기만 출력한다. 기존 조사 도구의 `--index`는 참고 후보 전체를 계속 제공한다.

WU-09는 개발용 `tools/wolfram_reference.py`를 관리한다. Python 3.10 이상에서 프로젝트 루트에서 실행한다. 앱과 배포 패키지는 이 도구를 호출하지 않는다.

```powershell
python -B tools/wolfram_reference.py --index
python -B tools/wolfram_reference.py ParametricPlot3D --form "ParametricPlot3D[{fx,fy,fz},{t,a,b}]"
python -B tools/wolfram_reference.py Solve --form "Solve[expr,x]" --form "Solve[expr,x,domain]"
python -B -m unittest discover -s tools -p test_wolfram_reference.py -q
```

`--index`는 앱 카탈로그와 옵션에 대응하는 공식 참조 URL 후보를 중복 없이 출력한다. 참조 문서를 직접 확인한 후 지원하려는 호출 구조만 `--form`으로 기입한다. 별도 사용 권한이 있는 로컬 UTF-8 HTML의 표시된 호출 형식은 `--html`로 구조화할 수 있다. 원문을 수집·배포하지 않고 [Wolfram 이용 조건](https://www.wolfram.com/legal/terms/wolfram/)을 따른다. 공식 웹사이트, 사용자 문서 또는 앱에서 자동으로 네트워크 요청을 보내지 않는다.

도구는 인수의 종류와 목록 구조, 공식 URL, 검토일, 수동 지정한 참조 버전을 JSON으로 출력한다. 형태가 같아도 기본값·정의역·옵션·실행 결과가 다를 수 있으므로 초기 상태는 미검증이다. WU-07 및 WU-08이 별도 재현식으로 실행하고 WU-04가 [검증 기준](ui-reference.md#10-첫-공개판-문법-호환-조사와-후속-업데이트-분류)에 따라 의미를 대조한다. 향후 앱이 새 명령·옵션을 추가하면 검토 목록과 카탈로그 대조 테스트를 함께 갱신한다.

## 문서 관리

| 문서 | 기준 내용 |
|---|---|
| `README.md` | 프로젝트 소개와 시작점, 기준 문서 링크 |
| `doc/architecture.md` | 아키텍처, 확정 및 미확정 기술 결정, 제품 범위 |
| `doc/math-spec.md` | 초기 수학 문법, 전개 규칙, 정답 및 오류 계약 |
| `doc/pm.md` | PM 총괄 책임, 담당 영역, 작업 배정 및 현재 마일스톤 |
| `doc/development.md` | 빌드, Git 및 문서 운영 방식 |
| `AGENTS.md` | Codex 공통 작업 규칙, 협업 방식, 보고 양식 |

새 파일 생성 전에 기존 파일과 담당 영역을 검색한다. 기존 문서에 해당 주제가 있으면 해당 문서를 갱신하고 필요한 곳에 링크한다. 문서 개정본, 날짜별 스냅숏이나 동일 내용의 사본을 만들 필요가 없다.

설계 또는 명세 변경의 추적은 해당 기준 문서의 Git diff와 커밋 이력을 활용한다. 새 주제에 독립적인 파일이 필요하면 기존 문서와 내용의 경계를 명확하게 둔다. 코드 동작과 문서가 달라지면 동일 작업 단위에서 필요한 기준 문서도 수정한다.

파일 생성·수정·삭제는 Git이 추적하도록 한다. 예전 내용은 `git log --follow -- <file>`이나 `git show <commit>:<file>`로 조회한다. 작업 완료보고에는 커밋 SHA 및 변경 경로를 남기며 동일한 변경 로그를 여러 문서에 반복 작성하지 않는다.

AI 작업 중 문서·코드·로그 조회와 보고의 중복을 줄이는 기준은 [공통 AI 작업 지침](../AGENTS.md#ai-작업-및-토큰-사용)을 따른다.
