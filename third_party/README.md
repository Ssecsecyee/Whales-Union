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

## 단계별 풀이 후보 1차 PoC

| 순위 | 프로젝트 및 조사 버전 | 실제 검증 결과 | 활용 방향 |
|---|---|---|---|
| P0 | [Mathsteps](https://github.com/google/mathsteps/tree/9d370c30f2d9c2b3650883e942f97c8abe6805f8) 0.2.0, Apache-2.0 | Node.js 22 컨테이너에서 오프라인 15개 입력 실행. 정상 대수식·인수분해 9개 결과 D1 코어와 일치. 방정식 2개 풀이 성공 | `ChangeTypes`, `simplifyExpression` 및 AST 변환 규칙을 선별해 C++로 이식 |
| P1 | [SymPy Gamma](https://github.com/sympy/sympy_gamma/tree/3da0b1756dfcdebdc308fafdb0b9f0268fdfb00a), BSD-3-Clause | SymPy 1.14에서 미분 9개 실행. 일반 규칙 7개 일치, `x**x`는 정답 일치 및 미지원 규칙 반환, 역삼각함수 사례 1개 실패 | `app/logic/diffsteps.py`의 규칙 트리 및 평가 로직 재사용 검토 |
| P1 | [SymPy manualintegrate](https://docs.sympy.org/1.14.0/modules/integrals/integrals.html), SymPy 1.14.0, BSD-3-Clause | 적분 11개 중 10개 규칙 트리 및 미분 검증 통과, 1개 미계산 | 적분 규칙 트리의 Python 연동 검토 |
| P2 | [Rubi](https://github.com/RuleBasedIntegration/Rubi/tree/61e9c18ea248061cd83c67882f7c91a73cef912d), MIT | 원본 적분 규칙·조건 및 단계 기록 형식 확인, 대표 규칙의 결과식 6개를 SymPy로 미분 검증. Mathematica 런타임 미설치로 Rubi 직접 실행은 미검증 | 적분 지원 범위 확장 시 규칙 및 조건 참고 |

Mathsteps는 `x/x`의 정의역 조건을 누락하고 잘못된 입력에 빈 단계 배열을 반환한다. `1/2x`도 D1의 명시적 의미와 단계 결과를 교차 확인할 수 없었으며, 일부 다변수 결과는 동류항 정리가 완료되지 않았다. 따라서 C++ 코어의 문법·정의역 검증 및 최종 정규화는 유지한다.

후속 구현은 Mathsteps의 분배, 거듭제곱 전개, 동류항 결합 및 분수 규칙부터 검토한다. 미분·적분은 별도 마일스톤에서 진행한다. 이 단계는 후보 검증이며 제품의 새 런타임 의존성 채택 및 규칙 포팅은 아직 진행 전이다.

원본 체크아웃과 PoC 출력은 로컬 `third_party/workbench/`에 보관한다.

다변수 동류항 처리의 보완 참고 자료로 [FLINT v3.4.0](https://github.com/flintlib/flint/tree/2b0788802abf62ec29d8e4a8f917993606e517e0)의 `src/fmpz_mpoly/combine_like_terms.c` 및 `src/fmpq_mpoly.h`를 확인했다. 동일 단항식의 지수 조합을 기준으로 계수를 합산하고 0항을 제거하는 알고리즘 개념을 활용한다. Mathsteps의 `lib/simplifyExpression/collectAndCombineSearch/` 규칙과 결합하되, FLINT 라이브러리는 제품 런타임 의존성에 추가하지 않는다.
