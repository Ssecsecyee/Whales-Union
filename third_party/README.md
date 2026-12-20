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

1차 PoC는 후보 검증을 위한 것이었다. D2 대수 규칙 구현은 Mathsteps의 분배, 거듭제곱 전개 및 동류항 결합 구조를 참고했다. D3 미적분 구현은 SymPy Gamma의 `app/logic/diffsteps.py`, `app/logic/intsteps.py`와 `manualintegrate`의 규칙 트리 사례를 참고하여 C++ 규칙을 구성했다. Rubi는 고난도 적분 확장 시 참고할 후보로 관리한다. 런타임 연산과 검증은 기존 SymEngine 및 Boost 구성으로 수행한다.

원본 체크아웃과 PoC 출력은 로컬 `third_party/workbench/`에 보관한다.

다변수 동류항 처리의 보완 참고 자료로 [FLINT v3.4.0](https://github.com/flintlib/flint/tree/2b0788802abf62ec29d8e4a8f917993606e517e0)의 `src/fmpz_mpoly/combine_like_terms.c` 및 `src/fmpq_mpoly.h`를 확인했다. 동일 단항식의 지수 조합을 기준으로 계수를 합산하고 0항을 제거하는 알고리즘 개념을 활용한다. Mathsteps의 `lib/simplifyExpression/collectAndCombineSearch/` 규칙과 결합하되, FLINT 라이브러리는 제품 런타임 의존성에 추가하지 않는다.

### D2-04R · 단변수 인수분해 및 일차·이차 방정식

조사 대상은 위에 고정된 SymEngine v0.15.0, Mathsteps 0.2.0, FLINT v3.4.0이다. 인수분해는 유리수 계수와 유리수 범위의 인수(Q), 일차·이차 방정식은 유리수 계수와 실수 해(R)를 대상으로 한다.

| 후보 | API 및 원본 규칙 근거 | 활용 방향과 통합 비용 |
|---|---|---|
| SymEngine (기존 MIT 및 포함 코드 라이선스) | `symengine/polys/basic_conversions.h`의 `from_basic<URatPoly>`, `polys/uratpoly.h`의 유리수 다항식, `solve.h`·`solve.cpp`의 `solve`, `solve_poly_heuristics`, `solve_poly_linear`, `solve_poly_quadratic`, `mp_class.h`의 `mp_gcd`, `mp_lcm`, `mp_perfect_square_p`, `mp_sqrt` | 기존 `wu_symengine`으로 exact 산술·계수·해 후보 검증. `solve.cpp`의 고차 인수분해 경로는 FLINT 조건부이며 `ntheory.h`의 `factor`는 정수 인수분해 함수다. 풀이 단계, 유리수 인수분해 및 실수 해 판정은 자체 C++ 규칙으로 구현한다. |
| Mathsteps (Apache-2.0) | `lib/factor/factorQuadratic.js`의 `factorSymbol`, `factorDifferenceOfSquares`, `factorPerfectSquare`, `factorSumProductRule`, `ConstantFactors.js`; `lib/solveEquation/EquationOperations.js`, `stepThrough.js`, `lib/ChangeTypes.js` | 공통인수·제곱차·완전제곱·합곱 규칙과 양변에 같은 연산 적용, 영인수법의 단계 흐름 참고. 일부 수치 연산이 JavaScript `Math.sqrt`·`math.gcd`에 의존한다. Node.js 및 `mathjs` 3.11.2 연결 대신 C++ exact 규칙을 사용한다. |
| FLINT (LGPL-3.0-or-later, 원본 `README.md`, `COPYING.LESSER`) | `src/fmpq_poly.h`의 `fmpq_poly_set_coeff_fmpq`, `fmpq_poly_get_numerator`, `fmpq_poly_get_denominator`; `src/fmpz_poly_factor.h`의 `fmpz_poly_factor`, `fmpz_poly_factor_get_fmpz_poly`, `fmpz_poly_factor_get_fmpz`; `src/qqbar.h`의 `qqbar_roots_fmpq_poly`, `qqbar_is_rational`, `qqbar_get_fmpq` | 유리수 다항식의 공통 분모를 분리하고 정수 다항식의 인수와 중복도를 얻는 방식 및 일반 대수적 근 처리 참고. C API용 데이터 변환·수명 관리, GMP/MPFR 추가 빌드 및 LGPL 배포 조건 검토가 필요하므로 초기 런타임에는 도입하지 않는다. |

FLINT의 정수 다항식 인수 결과 구조는 `src/fmpz_types.h`에 스칼라 `c`, 인수 배열 `p`, 중복도 `exp`, 인수 개수 `num`을 기록한다. `src/fmpq_types.h`의 유리수 다항식은 정수 계수 배열과 공통 분모 `den`을 가진다. Git 트리에는 `src/fmpz_poly_factor/factor.c`, `factor_quadratic.c`, `factor_squarefree.c`, `test/t-factor.c` 및 `src/qqbar/roots_fmpq_poly.c`가 있으나 로컬 sparse checkout/partial clone에는 해당 구현 본문이 없다. 따라서 헤더와 트리 구조만 확인했으며 FLINT 직접 빌드·실행은 미검증이다.

#### 로컬 PoC 결과

- **SymEngine / Windows x64 MSVC Debug** — 현재 BoostMP 구성의 기존 `symengine.lib` 및 생성 헤더에 `cl /EHsc /MDd /std:c++17`로 단독 C++ 프로그램을 링크하고 실행했다(종료 코드 0). `solve(..., rationals())`로 `0 → Rationals`, `1 → EmptySet`, `2*x+5/2 → {-5/4}`, `6*x^2+5*x+1 → {-1/2,-1/3}`, `x^2+2*x+1 → {-1}`, `x^2/2-1/8 → {-1/2,1/2}`, `x^2-1/4 → {-1/2,1/2}`, `x^2+2*x → {0,-2}`, `x^2+1 → EmptySet`을 확인했다. `solve(..., reals())`는 영다항식에서 `Reals`, 위 유리수 근의 경우 동일한 유한 해 집합을 반환했다. `x^2-2`는 Q와 R 양쪽에서 각각 `Intersection(Rationals, {sqrt(2), -sqrt(2)})`, `Intersection(Reals, {sqrt(2), -sqrt(2)})`로 남으므로 판별식으로 정의역을 판단하고 직접 해 집합을 만드는 규칙이 유용하다. `solve_poly_linear`·`solve_poly_quadratic` 직접 호출, `from_basic<URatPoly>`의 `x^2/2+3*x/2+1` 계수 `(1/2,3/2,1)`, 정수 완전제곱 검사 및 `1/2*(x-1/2)*(x+1/2)` 재전개 동치 검증도 통과했다.
- **Mathsteps / Node.js 24.24.0** — 원본 `node_modules`로 `require('./index.js').factor(input)` 및 `.solveEquation(input)`을 총 21개 입력에 실행했다(네트워크 설치 없음). 인수분해 10개 중 `x^2-4`, `x^2+2*x+1`, `6*x^2+5*x+1`, `x^2+2*x`, `-2*x^2+8*x-8`은 각각 제곱차·완전제곱·합곱·공통인수·완전제곱 규칙을 기록했다. `x^2-2`, `x^2+1`, `x^2-1/4`, `1/2*x^2-1/8`은 빈 단계를 반환했고, `1/2*x^2+3/2*x+1`에서는 정수 전용 GCD 예외가 발생했다. 방정식 11개 중 `2*x+3=1/2`, `x^2-4=0`, `6*x^2+5*x+1=0`, `x^2+2*x+1=0`, `x^2-1=0`, `x=x`, `x=x+1`, `2*x+3=2*x+3`은 풀이가 완료됐다. `x^2=2`, `x^2+1=0`, `1/2*x^2-1/8=0`은 빈 단계 또는 미완료 식을 반환했다. 중근은 `[-1,-1]`로 중복 반환되므로 해 집합과 인수 중복도를 구분한다.

#### 초기 C++ 구현 참고

- 입력의 변수·차수·유리수 계수를 검증하고 방정식은 양변의 차를 정규화한다. 차수 0부터 판정하여 영다항식과 상수 모순식, 이차항 상쇄 후 일차식을 처리한다.
- 인수분해는 공통 분모 LCM과 정수 계수 GCD를 이용하여 상수 인수를 분리하고, `ax²+bx+c`에서 `c=0`, 제곱차, 완전제곱 및 합곱 규칙을 적용할 수 있다. 일반 이차식은 판별식 `Δ=b²-4ac`가 음수가 아니고 기약 유리수의 분자·분모가 모두 완전제곱일 때만 유리수 선형인수로 분해한다. 두 근 `r₁,r₂`로 `a(x-r₁)(x-r₂)`를 구성하고 기존 전개를 통해 계수 동치를 검사한다. 중근의 인수 중복도를 보존하며 근이 유리수가 아니면 유리수 범위의 기약 인수를 유지한다.
- 방정식은 일차식 `-b/a` 및 이차식 판별식 규칙을 exact 산술로 적용한다. 실수 해 집합은 중복을 제거하고 각 해를 원래 방정식에 대입한다. `Δ<0`이면 실수 해가 없고, `Δ=0`이면 중근 하나, `Δ>0`이면 두 실근을 반환한다. 양수 비완전제곱 판별식의 해는 SymEngine의 정확한 `sqrt(Δ)` 표현을 보존한다. 유리수 범위의 기약 여부는 앞선 인수분해 규칙에 적용한다. 유형별 규칙 ID 및 변경 전후 수식을 기존 단계 구조에 저장한다.

#### 성능 및 메모리 측정 후보

기존 `whales-union-dev:d1` 이미지에서 `dpkg -l`과 헤더·CMake 패키지 경로를 검사한 결과 Google Benchmark와 FLINT 개발 패키지는 없다. Windows에서도 CMake 기본 검색 경로의 패키지 탐색(`find_package(benchmark CONFIG QUIET)`, `project(... NONE)`) 결과 `benchmark_FOUND=0`이었다. C++ 컴파일러를 활성화한 별도 탐색은 MSVC C1902 오류로 완료하지 못했다. `/proc/self/status`의 `VmHWM`은 읽을 수 있었으며 `/usr/bin/time`은 없다. 현재 SymEngine 구성도 `BUILD_BENCHMARKS_GOOGLE=OFF`이고 원본 `benchmarks/CMakeLists.txt`는 활성화할 때 `find_package(benchmark REQUIRED)` 및 `benchmark::benchmark` 연결을 사용한다. C++17 Release 단독 스모크에서 Windows `GetProcessMemoryInfo`와 Linux `getrusage`를 `steady_clock`과 함께 호출했고 모두 성공했다(각각 5,038,080 bytes 및 11,996 KiB의 해당 프로세스 최고값, 제품 벤치마크 기준값 제외).

| 후보 | 측정 방식 및 비용 |
|---|---|
| C++ 표준 라이브러리 + OS 메모리 지표 (초기 권장) | `std::chrono::steady_clock`으로 준비 구간을 제외한 반복 호출의 wall time을 측정하고 중앙값·p95를 산출한다. Linux `getrusage(RUSAGE_SELF).ru_maxrss` 또는 `/proc/self/status`의 `VmHWM`은 KiB, Windows `GetProcessMemoryInfo`의 `PeakWorkingSetSize`는 바이트다. 프로세스 생애의 최대 상주 메모리이므로 입력별 비슷한 조건의 새 프로세스를 사용한다. 추가 C++ 의존성 없이 초기 기준선을 얻을 수 있다. |
| [Google Benchmark](https://github.com/google/benchmark/blob/main/docs/user_guide.md) (Apache-2.0, 현재 환경에서 패키지 미발견) | 반복 실행 및 워밍업, 결과 최적화 방지 도구, JSON·CSV 출력과 사용자 통계가 제공된다. p95는 반복 결과의 사용자 통계가 필요하고 메모리 관리는 자체 `MemoryManager` 구현을 요구하므로 OS RSS 계측은 별도로 필요하다. 향후 별도 벤치마크 개발 의존성으로 채택할 수 있으며 고정 버전 선정·설치·실행은 미검증이다. |

측정은 동일 하드웨어의 Release 구성에서 입력·계수 크기 및 최대 차수, 결과 항 수, 반복 횟수와 시간 단위를 함께 기록한다. 실행 결과를 확인하여 최적화로 연산이 제거되는 것을 방지하고, 초기 PoC 결과와 별도로 성능 기준을 수립한다.
