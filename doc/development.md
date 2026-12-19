# 개발 운영 규칙

## 빌드와 검증

현재 CMake 하네스는 초기 프로젝트 골격이다. CMake 3.25 이상, Ninja 및 C++ 컴파일러가 필요하다. 실제 코어, 규칙 및 테스트 타깃은 담당 모듈을 구현할 때 추가된다.

| 환경 | 도구 |
|---|---|
| Windows | Visual Studio의 MSVC x64/x86, CMake, Ninja, Windows SDK |
| Linux | WSL2 또는 Docker, GCC/Clang, CMake, Ninja |
| 패키지 | vcpkg 및 버전 고정. SymEngine 의존성 구성이 확정되면 명시 |

Windows에서는 x64 Native Tools Command Prompt 또는 동일한 MSVC 개발 환경에서 실행한다.

```powershell
cmake --preset windows-debug
cmake --build --preset windows-debug
ctest --preset windows-debug
```

Linux에서는 다음을 실행한다.

```bash
cmake --preset linux-debug
cmake --build --preset linux-debug
ctest --preset linux-debug
```

릴리스 구성은 각각 `windows-release`, `linux-release`에 정의한다. 테스트 프리셋은 등록된 테스트가 없으면 실패하도록 설정한다. 초기 골격에서 빌드 성공은 제품 기능의 구현을 증명하지 않는다.

빌드 생성물은 `build/` 아래에서 관리한다. CMake 빌드 규칙은 `CMakeLists.txt`와 `CMakePresets.json`을 단일 기준으로 사용한다. 개발 환경마다 다른 로컬 경로는 `CMakeUserPresets.json`을 사용한다.

테스트 타깃 및 의존성 추가, Docker에서 실제 엔진의 테스트, GitHub CI 연동은 WU-01 및 WU-04가 실제 엔진 구현과 함께 완성한다.

외부 라이브러리의 원본 소스 조사, PoC 및 채택 절차는 [third_party 운영 규칙](../third_party/README.md)을 따른다.

### Docker 기반 Linux 개발 (Windows)

Docker Desktop을 Linux 컨테이너 모드로 실행한다. 프로젝트 또는 작업 Worktree의 루트에서 PowerShell로 다음 명령을 실행한다.

```powershell
docker build --tag whales-union-dev docker
docker run --rm --mount "type=bind,source=$($PWD.Path),target=/workspace" whales-union-dev bash -c "cmake --preset linux-debug && cmake --build --preset linux-debug"
```

개발 이미지는 Ubuntu 24.04 LTS와 GCC, CMake, Ninja, Git을 사용한다. 이미지 빌드에는 최초 이미지 및 패키지 다운로드를 위한 인터넷 연결이 필요하다. `docker/`만 이미지의 빌드 컨텍스트로 사용하며, 실행 시 프로젝트를 `/workspace`에 마운트한다. 빌드 결과는 호스트의 `build/linux-debug/`에 저장된다. 동일 Worktree에서 WSL2와 Docker를 전환할 때는 `cmake --preset linux-debug --fresh`로 CMake 캐시를 다시 생성한다.

위 명령은 초기 골격의 CMake 구성과 빌드 경로를 확인하는 스모크 검증이다. 실제 테스트 타깃이 추가되면 다음 명령으로 검증한다.

```powershell
docker run --rm --mount "type=bind,source=$($PWD.Path),target=/workspace" whales-union-dev ctest --preset linux-debug
```

현재는 등록된 테스트가 없으므로 CTest 명령은 실패한다.

## Git 운영

| 브랜치 | 용도 |
|---|---|
| `main` | 통합 검증된 기준 버전 |
| `feature/<작업명>` | 기능 개발 |
| `fix/<작업명>` | 오류 수정 |
| `research/<작업명>` | 기술 검증 및 PoC |
| `release/<버전>` | 필요한 경우 배포 준비 |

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

## 문서 관리

| 문서 | 기준 내용 |
|---|---|
| `README.md` | 프로젝트 소개와 시작점, 기준 문서 링크 |
| `doc/architecture.md` | 아키텍처, 확정 및 미확정 기술 결정, 제품 범위 |
| `doc/pm.md` | PM 총괄 책임, 담당 영역, 작업 배정 및 현재 마일스톤 |
| `doc/development.md` | 빌드, Git 및 문서 운영 방식 |
| `AGENTS.md` | Codex 공통 작업 규칙, 협업 방식, 보고 양식 |

새 파일 생성 전에 기존 파일과 담당 영역을 검색한다. 기존 문서에 해당 주제가 있으면 해당 문서를 갱신하고 필요한 곳에 링크한다. 문서 개정본, 날짜별 스냅숏이나 동일 내용의 사본을 만들 필요가 없다.

설계 또는 명세 변경의 추적은 해당 기준 문서의 Git diff와 커밋 이력을 활용한다. 새 주제에 독립적인 파일이 필요하면 기존 문서와 내용의 경계를 명확하게 둔다. 코드 동작과 문서가 달라지면 동일 작업 단위에서 필요한 기준 문서도 수정한다.

파일 생성·수정·삭제는 Git이 추적하도록 한다. 예전 내용은 `git log --follow -- <file>`이나 `git show <commit>:<file>`로 조회한다. 작업 완료보고에는 커밋 SHA 및 변경 경로를 남기며 동일한 변경 로그를 여러 문서에 반복 작성하지 않는다.
