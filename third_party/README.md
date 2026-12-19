# 외부 오픈소스 작업 영역

Whales Union 제품 소스와 외부 오픈소스의 조사·시험 환경을 구분하는 디렉터리다.

## 디렉터리

| 경로 | 역할 | Git 관리 |
|---|---|---|
| `workbench/` | 원본 저장소 체크아웃, 임시 수정 및 PoC | 프로젝트 Git에서 제외 |
| `patches/` | 채택된 라이브러리에 필요한 자체 수정 패치 | 필요할 때 추가 및 추적 |

원본 소스는 먼저 `workbench/<library>/`에 내려받는다. 예를 들어 SymEngine을 조사할 때 다음 명령을 실행할 수 있다.

```bash
git clone https://github.com/symengine/symengine.git third_party/workbench/symengine
```

## 조사 및 채택 절차

1. 원본 저장소 URL, 라이선스 및 시험할 태그 또는 커밋을 확인한다.
2. 원본 체크아웃에서 별도로 빌드하고 지원 기능, 정확도와 성능을 검증한다.
3. 담당 채팅은 조사 버전, 실행 조건, 결과, 변경 필요성과 채택 의견을 보고한다.
4. 채택 시 vcpkg 또는 CMake 의존성 구성에서 확정 버전을 고정한다. 직접 수정이 필요한 경우 검증된 패치나 원본 이력을 가진 Fork를 사용한다.
5. 실제 제품 연결 코드는 담당 모듈에서 관리하고, 채택 상태 및 재현에 필요한 버전·패치·라이선스 정보를 프로젝트 Git에 기록한다.

원본 체크아웃과 PoC 결과물을 임시 보관하는 동안 독립적인 외부 Git 저장소의 이력을 유지한다. 채택한 라이브러리는 잠금 정보, 고정된 저장소 참조 또는 버전 관리 패치로 재현할 수 있어야 한다.

## D1 채택 의존성

| 라이브러리 | 고정 버전 | 라이선스 |
|---|---|---|
| [SymEngine](https://github.com/symengine/symengine/tree/04d77d48ece96dda1a31ced7e6f24206bdb8f6e9) | `v0.15.0` · `04d77d48ece96dda1a31ced7e6f24206bdb8f6e9` | [MIT, 포함된 코드의 BSD-3-Clause 및 기타 조건](https://github.com/symengine/symengine/blob/04d77d48ece96dda1a31ced7e6f24206bdb8f6e9/LICENSE) |
| [Boost](https://www.boost.org/releases/1.83.0/) | `1.83.0` | [BSL-1.0](https://www.boost.org/LICENSE_1_0.txt) |

SymEngine을 정적 라이브러리로 구성하고 `INTEGER_CLASS=boostmp`를 사용한다. GMP와 별도 다중 정밀도 라이브러리는 초기 의존성에서 제외한다. Boost는 정확한 정수·유리수 연산을 위한 헤더 의존성이다. SymEngine의 자체 RCP를 활성화하고 MSVC는 프로젝트와 동일한 런타임을 사용한다. 상위 라이브러리의 테스트·벤치마크 빌드는 초기 제품 빌드에서 비활성화한다.

버전은 CMake 구성에서 고정하며, 원본 라이브러리의 라이선스 및 포함된 저작권 고지의 배포 반영 여부는 제품 패키징 단계에서 확인한다. 빌드 연결 및 실행 방법은 [개발 운영 규칙](../doc/development.md#빌드와-검증)을 따른다.
