# 수학 노트북 사용 흐름 조사 및 v0.3.0 우선순위 (D6-10)

조사 기준은 Whales Union `c39a45d` (v0.2.0 이후)와 Wolfram Language 공식 문서다. 아래의 제품 비교는 기능과 작업 흐름을 대상으로 하며 화면 디자인은 Whales Union의 자체 브랜드와 Qt 인터페이스를 따른다. 실제 사용법은 [노트북 안내](ui.md), 연산 계약은 [수학 명세](math-spec.md), 배정·통합은 [PM 관리 문서](pm.md)를 기준으로 한다. 첫 공개 대상은 현재 배포 경로인 Windows x64로 제안한다.

## 1. 첫 공개판 범위 요약

| 구분 | 범위 |
|---|---|
| 현재 구현 및 작은 개선 | 빈 `.wun`에서 수식·텍스트 입력, 선택/전체 실행, 연산 설정, 연결된 결과·단계, 셀 삽입·연속 묶음, 저장·재열기, 변수·함수·이전 결과, 분수·제곱근·지수의 단일 구조 편집, 입력 템플릿, 자동완성·미리보기, 6종 그래프와 이미지 저장, 라이트·다크. 빈 화면 안내와 입력 도구 노출, 단축키 충돌 해소, 결과·오류 상태 및 그래프 내보내기 발견성은 기존 동작 위에서 개선 가능. |
| v0.3.0에 필요한 신규 기능 | ① 셀 내부의 중첩 수식 직접 편집과 안정적인 원문 왕복 모델 ② 실행 가능한 예제와 검색을 포함한 오프라인 명령 도움말 ③ 영어 기본 UI 및 한국어 전환, 오류와 도움말 번역, 설정 영속 ④ 세션 실행 번호와 저장·복원 상태의 명확한 표시, 안전한 복구 ⑤ 배포 자원 검증 및 일반 사용자 인수 시험. 개발 범위는 현재 지원 연산에 맞춘다. |
| 후속 업데이트 | 행렬·벡터 계산, 복소수·고차 방정식·고급 미적분과 수치해석, 깊은 구조의 고급 수학 서식, 중첩 문서 계층·고급 스타일시트, 다중 문서와 창, 광범위한 파일 내보내기·호환, 적응형 표본·동적 제어 및 고급 성능 최적화, OCR·AI·클라우드·외부 확장. |

### 최우선 여섯 가지 (제안)

| 순서 | 작업 / 완료 기준 | 담당·선행 조건 |
|---|---|---|
| R1 | 기본 노트북 UX. 빈 화면에서 수식 입력을 바로 시작하고 커서 위치에 셀·템플릿을 삽입한다. 메뉴와 리본에서 입력 도구를 발견할 수 있고 단축키·편집·묶음·실행 동작이 일관된다. [문구 및 예제 표시 기준](#노트북-문구-및-예제-표시-기준)을 적용하고 IME, 좁은 창, 키보드-only 경로를 확인한다. | WU-05, WU-04. 기존 Qt 동작 재사용. |
| R2 | 2D 입력. 분수·근호·지수의 셀 내 부분식과 중첩, 템플릿 기반 미분·적분 인수를 키보드로 편집하고 텍스트로 전환한다. 괄호·부호·우선순위가 유지되고 저장·재열기 및 실행까지 왕복한다. | WU-05. 구조 편집 모델과 커서 정책 설계, WU-07 문법 계약 검토, WU-04 동치 검증. |
| R3 | 오프라인 도움말. 모든 지원 명령의 이름·서명·지원 한계·예시를 검색하고 예시를 새 셀 또는 현재 편집 위치에 삽입해 실제 실행한다. F1 또는 도움말 메뉴로 문서에 접근한다. | WU-07 명령 데이터, WU-05 도움말 UI, WU-04 예제 실행. R4와 공통 리소스 형식 조율. |
| R4 | 국제화·가독성. 영어 기본, 한국어 선택, 메뉴·오류·도움말·설정 페이지 번역. 언어·테마·문서 확대율을 앱 재시작 후에도 복원하고 글꼴·포커스·대비를 확인한다. | WU-05 공통 번역과 설정, WU-07·08 진단 메시지, WU-01 리소스 배포. |
| R5 | 실행 신뢰성·문서 복구. 실행 번호와 결과의 최신 여부, 실패·복원 상태 및 전체 실행 시 세션 초기화를 확인할 수 있다. 안전 저장, 미저장 변경 복구, 오래된 문서 왕복을 검증한다. | WU-08 세션, WU-05 문서/UI, WU-04 회귀. 강제 중단이 필요한 경우 WU-02와 별도 협의. |
| R6 | 공개판 인수. 새 Windows 사용자 계정 또는 깨끗한 호스트에서 네트워크 없이 실행하고 도움말, 출력 렌더링, 그래프 저장, 양 언어와 예제까지 검증한다. 사용자 과업과 기존 자동 테스트를 통과한다. | WU-01 패키징, WU-04 품질, WU-05 UX, WU-00 공개 범위·버전 승인. R1–R5 완료 후. |

R1–R6은 이 조사의 제안 순서다. 기존 PM의 P0–P6 기능 분류와 실제 작업 ID는 [PM 관리 문서](pm.md)에서 관리한다.

### 노트북 문구 및 예제 표시 기준

- 빈 수식·텍스트·그래프 셀과 셀 선택·포커스 상태에서 자동으로 표시되는 예제 수식, 입력 예시, 반복 안내 문구를 제거한다. 일반 그래프 셀 생성 시 예제 식의 자동 삽입도 개선 대상으로 검토하고, 사용자가 명시적으로 선택한 입력 템플릿은 편집 가능한 형태로 제공한다.
- 예제와 사용법은 도움말·명령 검색에서 사용자가 요청할 때 제공한다. 자동완성 및 입력 중인 함수의 인수 도움말은 작업 맥락에 맞게 유지한다.
- 입력·출력 제목은 실제 실행 번호 계약에 맞춰 `In[n]`·`Out[n]` 형태로 간소화하고, 반복적인 완료 문구와 원본 복사 버튼은 상태 표시줄·문맥 메뉴로 정리한다. 실행 중·오류·정의역·계산 조건·단계별 풀이와 접근성 레이블은 필요한 정보를 유지한다.
- 인수 기준은 새 문서와 빈 셀 생성, 기존 셀 선택 및 편집, 그래프 입력 중에도 예제 문구가 불필요하게 나타나지 않고 도움말을 통해 예제를 찾아 실행할 수 있는 것이다. 단계적 구현은 R1과 R3에서 진행한다.

## 2. 문서·셀·계산 작업 흐름

Wolfram 노트북은 하나의 문서에서 입력·출력·본문·그래픽을 함께 다루고 입력 평가와 문서 내 위치를 분리한다. 셀 스타일, 셀 그룹, 계층형 제목, 문서 옵션을 갖춘 편집 가능 문서로도 사용한다. [Using a Notebook Interface](https://reference.wolfram.com/language/tutorial/UsingANotebookInterface.html?view=all), [Notebooks as Documents](https://reference.wolfram.com/language/tutorial/NotebooksAsDocuments.html?view=all), [Manipulating Notebooks](https://reference.wolfram.com/language/tutorial/ManipulatingNotebooks.html)

| 기능 | Whales Union 현재 구현·제약 | 공개판 결정 / 확인 기준 |
|---|---|---|
| 새 문서, 파일·저장 | UTF-8 JSON 기반 `.wun` v2, v1 읽기, 새 문서·열기·다른 이름으로 저장, `QSaveFile` 원자적 저장, 미저장 확인 대화상자. 하나의 활성 문서. | R1/R5. 빈 셀에서 즉시 입력 가능, 파일명·수정 상태 인지, 잘못된 파일을 열어도 기존 문서 유지. `.nb` 변환과 다중 창은 후속. |
| 셀 삽입·삭제·선택·커서 | 선택 아래 수식/텍스트/그래프 삽입, 왼쪽 선택선, 키보드 이전·다음 및 범위 선택, 삭제. 마지막 수식의 성공한 키보드 실행 후에만 빈 셀 추가 및 조건부 포커스 이동. | R1. 입력 내부 커서, 셀 사이 이동, 범위 선택을 구별. 시작·중간·마지막에서 입력/출력 순서를 보존. 셀 이동·복사·분할/병합은 작게 독립 배정 가능. |
| 텍스트·서식·그룹 | 일반 텍스트 셀, 연속 셀 그룹과 접힘 저장, 접힌 셀까지 전체 실행. 그룹 안에 그룹을 만드는 기능과 제목/본문 스타일 계층, 리치 텍스트 편집은 미지원. | R1. 기본 문서 서식, 그룹 조작과 접힌 범위 선택을 쉽게 발견. 제목 계층·스타일시트·출력 분리 편집은 후속. |
| 실행 및 작업 순서 | Shift+Enter, 선택 실행, 전체 실행. 엔진 작업은 별도 Qt 스레드, 실행 중 변경 제한, 결과 점진 갱신 및 단계 지연 렌더링. | R5. 실행 중/완료/실패/이전 결과를 분명히 표시, 기존 스크롤 반응성 유지. 실행 대기열 취소는 호출 사이의 안전한 경계에서 검토. |
| 결과·단계·오류 | 입력 아래 결과, 단계, 정의역, 실근, 정적분 끝점. 원본 복사·확대 가능, 입력 또는 연산 설정 수정 시 이전 표시 결과 삭제. | R4/R5. 번역 가능한 진단, 결과 참조 가능 여부 및 실행 번호 표시, 원본 수식 복사 유지. 결과의 임의 수정과 전체 문서 인쇄/PDF는 후속. |
| 세션과 이전 결과 | `a=5`, `f(x)=...`, `f[x_]:=...`, `%`, `Out[n]`을 지원. 매개변수·독립 변수 우선, 오류 난 정의는 종전 값을 보존. `%`는 가장 최근 참조 가능한 스칼라, `Out[n]`은 오류·그래프를 포함한 실행 시도 번호. 재귀·순환 정의 및 근 집합·조건부 결과의 스칼라 참조는 미지원. | R5. 실행 번호와 문서 번호의 차이, 수정·삭제한 정의는 세션에 남을 수 있다는 점, 전체 실행이 세션을 초기화한다는 점을 UI와 도움말에 표시. 일반 패턴 규칙·기호 속성·임의 표현식 이력은 후속. |
| 재열기·재실행·복구 | 저장 결과를 표시하고 기존 출력이 있던 셀 및 실행된 그래프를 문서 순서로 재평가해 세션을 재구성. 과거 실행 순서 전체를 기록하지 않으므로 결과가 달라질 수 있고 불일치를 표시. 미실행 셀은 재열기 시 실행하지 않음. | R5. 재구성/저장 출력/현재 결과 상태, 실행 순서에 따른 불일치를 재현하는 시험. 복구 초안을 별도로 보존하고 원본 파일은 명시적 저장 시 갱신. 과거 실행 이력 영속은 후속 설계 가능. |

구현 근거는 [main.py](../ui/main.py), [notebook.py](../ui/notebook.py), [session.py](../ui/session.py), [노트북 안내](ui.md)다. Wolfram은 입력/출력 번호와 이전 실행 참조, 편집·평가·출력의 관계를 공식 안내한다. [Doing Computations in Notebooks](https://reference.wolfram.com/language/tutorial/DoingComputationsInNotebooks.html), [Using a Text-Based Interface](https://reference.wolfram.com/language/tutorial/UsingATextBasedInterface.html)

## 3. 수식 입력·메뉴·도구

| 기능 | 현재 구현·제약 | 공개판 결정 / 확인 기준 |
|---|---|---|
| 메뉴·리본·팔레트 | 문서, 셀 삽입, 실행, 보기 리본과 공유 QAction. 별도 수식 입력 메뉴에 분수·근호·지수 직접 편집과 6개 템플릿. 항상 접근 가능한 기호 팔레트 없음. | R1. 키보드 접근 가능한 수식 도구를 현재 커서에 적용, 선택된 부분식 유지. 텍스트 설명·툴팁 제공, 좁은 창에서도 접근. |
| 1D 입력 | QPlainTextEdit 기반 입력, IME, undo/redo, 커서에서 템플릿, Tab/Shift+Tab 인수 탐색, 안전한 자동완성과 구문 강조. 250ms 지연 미리보기, 미지원/600자 초과는 생략. | R1/R2. 일반 편집과 구조 입력의 왕복 경로 및 모든 모드의 붙여넣기, 선택·취소·되돌리기를 검증. |
| 2D 입력 | `1/(x+1)`, `sqrt(x+1)`, `(x+1)^(1/2)`처럼 하나의 구조가 셀 전체인 경우 분자/분모·근호 내부·밑/지수를 직접 편집. 내부 중첩은 평문. 모드만 변경하면 원문을 유지하고 `.wun` 선택 필드로 모드 복원. 기본 전개가 지정된 직접 편집은 기존 정확한 기호 정규화 경로로 평가. | R2. 셀 일부에 구조를 삽입하고 분수 안의 근호와 그 지수를 단계적으로 편집. 예: `(sqrt(x+1))/(2^3)`. `-x^2`와 `(-x)^2`의 구별, 빈 인수 오류, 정의역 및 명시적인 연산 선택 유지. |
| 기호·수학 함수 | 영문 명령, `Pi` 및 일부 대문자/소문자 함수 표기 변환. 엔진이 허용하는 명시적 산술 표현을 중심으로 계산. | R1/R3. π, 지수·근호 등 지원 기호를 팔레트에서 넣고 파서가 허용하는 정규 원문으로 변환. 허용되지 않은 임의 유니코드 및 암묵곱은 명시적으로 안내. |
| 미분·적분, 행렬 | `D`, `Integrate`, 정적분 범위 및 기존 입력 템플릿. 지원된 미적분은 수학 명세로 검증. 직접 편집 가능한 적분 기호/미분 연산자 구조 및 행렬 입력·행렬 연산은 미구현. | R2에서 미분·적분 인수 편집을 원활하게 제공하고 지원 범위 안에서 실행. 고급 적분 구조, 행렬 차원·입력 모델, 연산 API는 후속. |
| 출력 조판 | MathText/STIX 오프라인 렌더링, 분수·근호·수학 함수·조건·실근, 이미지 캐시, 원본 텍스트 대체와 확대. | R1/R4. 테마·확대·한글·길거나 실패하는 수식에서 원문 가독성, 원본 복사 보존. 출력 조판을 입력의 구조 편집 모델로 직접 사용하지 않는다. |

현재 코드 [editor.py](../ui/editor.py), [structured_input.py](../ui/structured_input.py), [fraction.py](../ui/fraction.py), [formula.py](../ui/formula.py), [completion.py](../ui/completion.py), [commands.py](../ui/commands.py)와 대조했다. Wolfram은 일반 입력과 2D 구조 사이 탐색, 분수·위첨자·근호·행렬, 기호 입력과 삽입 팔레트를 지원한다. [Entering Input in Notebooks](https://reference.wolfram.com/language/tutorial/EnteringInputInNotebooks.html.en), [Input and Output in Notebooks](https://reference.wolfram.com/language/tutorial/InputAndOutputInNotebooks.html.en?source=footer), [Mathematical and Other Notation](https://reference.wolfram.com/language/tutorial/MathematicalAndOtherNotation.html?view=all), [Palettes](https://reference.wolfram.com/language/guide/Palettes.html)

R2의 구현 제안은 텍스트·분수·근호·지수 노드를 가진 제한된 구조 모델과 Qt 기반 위치/선택/되돌리기 계약이다. 기존 지원 위젯을 재사용하는 검증용 프로토타입부터 만들고, 원문 직렬화는 기존 문법 및 `.wun` 호환을 유지한다. 구조 표현을 복원할 추가 데이터가 필요하다면 구버전 읽기 및 재저장 시의 손실 조건을 명시한다. 현재 로컬 MathText와 Qt로 구현 가능성을 먼저 검증하며, 다른 편집 엔진 도입은 오프라인·라이선스·패키지 영향 검증 후 PM이 결정한다. 행렬·고급 문법은 연산 코어 지원과 동치 검증이 선행한다.

## 4. 키보드 매핑과 충돌

Wolfram 현행 공식 키 목록의 Windows/Linux형 표기와 구버전 공식 OS별 표를 교차 확인했다. macOS에서 파일 편집 명령은 일반적으로 Command, 수학 구조 편집은 별도의 물리 Control 키를 사용한다. macOS 및 X Window의 구체 매핑 일부는 Mathematica 5.2 공식 표와 별도 공식 교육 자료에서 확인한 역사적 정보이며 최신 네이티브 앱에서 재확인할 대상이다. [현행 Keyboard Shortcut Listing](https://reference.wolfram.com/language/tutorial/KeyboardShortcutListing.html), [공식 OS별 표(5.2, 역사적 참고)](https://media.wolfram.com/brochures/mathematicashortcuts.pdf), [Wolfram 교육 자료 p.41](https://library.wolfram.com/infocenter/ID/8511/NotebooksAndDocumentsPart1.pdf#page=41)

| 조작 | Wolfram Windows/Linux형 공식 표기 | macOS 공식 참고 (상기 유의) | Whales Union 현재 / R1 결정안 |
|---|---|---|---|
| 파일 새로·열기·저장·다른 이름 | Ctrl+N/O/S, Ctrl+Shift+S | Cmd+N/O/S, Cmd+Shift+S | 동일 Win 바인딩으로 구현. 향후 macOS에서는 Qt 플랫폼 표준 키 사용. |
| 닫기·인쇄·검색 | Win Ctrl+F4 / X Ctrl+W(역사적), Ctrl+P, Ctrl+F, F3/Shift+F3 | Cmd+W/P/F | 창 닫기는 OS 기본, 문서 검색·인쇄 메뉴 없음. 공개판 도움말 검색 우선, 인쇄 후속. |
| 선택·복사·잘라내기·붙여넣기·되돌리기 | Ctrl+A/C/X/V/Z | Cmd+A/C/X/V/Z | Qt 입력란 기본 동작. 구조 편집에서도 범위와 되돌리기 동작 시험. |
| 셀 실행 | Shift+Enter 또는 숫자 패드 Enter | Shift+Return/숫자 패드 Enter | Shift+Return/Enter 구현. 숫자 패드 단독 Enter는 현재 명시 매핑 없음. Shift+Enter 유지. |
| 현재 위치 내 평가 | Ctrl+Shift+Enter | Cmd+Return(공식 교육 자료) | **동일 Windows 키가 WU 전체 실행**. 기존 문서 전체를 의도치 않게 재실행할 위험. 공개판에서는 WU 전체 실행 키를 별도 후보(예 Ctrl+Alt+Enter, 충돌 시험 필요)로 변경하거나 의미를 명시한 확인을 제공. 현재 위치 내 평가는 후속. |
| 이전 입력/출력 삽입 | Ctrl+L / Ctrl+Shift+L | OS별 최신 매핑 미확인 | 없음. 현재 `%`, `Out[n]`으로 결과 참조. 원본 입력·결과 복사 제공. |
| 텍스트·입력 셀 스타일 | Alt+7 / Alt+9, Alt+Enter 같은 스타일 셀 | 최신 OS 매핑 미확인 | Ctrl+T / Ctrl+M은 새 셀 삽입. 현재 의미와 도움말 유지. |
| 셀 탐색·범위 선택 | 셀 경계 커서·선택, Ctrl+Home/End는 노트북 시작/끝 | OS별 최신 매핑 미확인 | Ctrl+PageUp/Down, Ctrl+Shift+PageUp/Down. 텍스트 내부 이동은 Qt 기본 유지. |
| 분할·병합·묶기·해제 | Ctrl+Shift+D/M/G/U, Ctrl+' 접기 | OS별 최신 매핑 미확인 | 연속 묶기·해제·접기는 메뉴로 제공. 분할·병합 없음. 먼저 묶음 단축키 검토. |
| 자동완성 및 문서 | Ctrl+K, Ctrl+Shift+K, F1 | 최신 OS 매핑 미확인 | 자동 팝업, Enter/Tab/Esc 조작. F1은 R3에서 명령 도움말과 연결. |
| 분수·제곱근·지수 | Ctrl+/, Ctrl+2, Ctrl+^ (Ctrl+6 대체), 첨자 Ctrl+_ | 물리 Ctrl 기반(역사적) | 현재 메뉴 진입만 가능. R2와 함께 키 매핑 확정, 입력 상태별 적용. |
| 현재 구조 벗어나기·자리 이동 | Ctrl+Space, Tab/Shift+Tab, Ctrl+Tab/Shift+Ctrl+Tab(표현식 탐색) | 물리 Ctrl 기반(역사적) | Tab/Shift+Tab 템플릿 인수 탐색·직접 편집. 자동완성 선택과 충돌 방지. Ctrl+Space는 한영 IME/OS 동작과 충돌 가능하므로 실제 IME 시험 후 도입. |
| 행렬 행·열 삽입 | Ctrl+Enter / Ctrl+, | OS별 최신 매핑 미확인 | 행렬 미지원. |
| 중단·대기열 제거 | Alt+. / Shift+Alt+., 인터럽트 Alt+, | Cmd+.(역사적), Cmd+Option+. 인터럽트 | 실행 중 사용자 취소 UI 없음. 안전한 대기열 취소·작업 취소가 준비되면 매핑. |

이전 입력/출력 조작은 [Your First Wolfram Language Calculations](https://reference.wolfram.com/language/tutorial/YourFirstWolframLanguageCalculations.html.en), 중단의 차이는 [Interrupting Calculations](https://reference.wolfram.com/language/tutorial/InterruptingCalculations.html), [Abort a Computation](https://reference.wolfram.com/language/workflow/AbortAComputation.html)에 따른다. WU는 [main.py](../ui/main.py)의 QAction/QShortcut, [editor.py](../ui/editor.py)와 [completion.py](../ui/completion.py)의 키 이벤트 처리 기준이다. 구현 시 메뉴와 도움말에 동일한 키를 표시하고 실제 Windows 키보드·한글 IME·숫자 패드에서 검증한다. macOS/Linux 네이티브 UI 출시는 별도의 인수 대상이다.

## 5. 명령 검색·오프라인 도움말·언어

Wolfram 입력 도우미는 문맥별 명령·인수·선택지, 문서 연결과 실행 가능한 예제를 제공한다. 인터페이스 언어와 메시지 언어, 문서 자원의 언어는 설정과 지원 자원에 따라 달라진다. [Using the Input Assistant](https://reference.wolfram.com/language/tutorial/UsingTheInputAssistant.html), [Use Wolfram Language Documentation](https://reference.wolfram.com/language/workflow/UseWolframLanguageDocumentation.html), [Configure for a Non-English Interface](https://reference.wolfram.com/language/workflow/ConfigureForANonEnglishInterface.html?view=all), [Language](https://reference.wolfram.com/language/ref/Language), [$Language](https://reference.wolfram.com/language/ref/%24Language.html)

| 기능 | 현재 구현 | v0.3.0 신규 구조 / 완료 기준 |
|---|---|---|
| 지원 명령 검색 | `Expand`, `Factor`, `Solve`, `D`, `Integrate`, `Plot`, `Plot3D`, `ParametricPlot`, `ParametricPlot3D`, `DensityPlot`, `ContourPlot` 및 지원 함수의 자동완성·간단한 서명·설명. | R3. 명령 ID·별칭·인수·지원 옵션·분류·예제·제약·번역 키를 가진 로컬 카탈로그를 제안. 명령·함수·한국어 설명으로 검색하고 명령 편집 문맥 F1로 열기. |
| 실행 가능한 도움말 | 저장소의 `graphs.wun`, `session-graphs.wun` 예제 및 개발 문서. 앱 자체의 명령별 도움말 검색/예시 삽입 기능 없음. | R3. 실제 지원 문법과 동일한 원문 예제를 복사/셀 삽입. 사용자가 예시를 명시적으로 실행하면 기대 결과와 조건이 일치. 미지원 명령은 지원 범위 안내. 자료는 자체 작성·패키징. |
| 언어와 메시지 | 메뉴/상태/대화상자 등에 한국어 상수가 있고 영문 명령·함수와 엔진 진단이 혼재. 사용자 언어 설정·번역 카탈로그 없음. | R4. 영어 기본, 한국어 선택. 계산·문서 원문 및 명령 ID는 동일. 번역 키와 인수를 분리하여 UI/명령/세션 오류 메시지를 번역하고 기존 엔진 진단은 필요시 상세 정보에 보존. Qt 표준 대화상자도 언어 시험. |
| 설정과 지속성 | 라이트·다크 및 미리보기 토글. `QSettings`/`QTranslator` 기반 구현 없음. | R4. Qt 번역 리소스 또는 동일한 메시지 키 계약과 QSettings 기반 사용자 설정. 언어·테마·미리보기·확대율·최근 파일을 재실행 후 복원. 번역 누락은 영어로 표시. 문서 내용은 언어 전환과 무관하게 유지. |

근거는 [completion.py](../ui/completion.py)의 목록, [commands.py](../ui/commands.py), [advanced_commands.py](../ui/advanced_commands.py), [session.py](../ui/session.py), [main.py](../ui/main.py)의 메뉴·진단 그리고 [수학 명세](math-spec.md)다. 명령 데이터 변경은 WU-07, 세션 오류 변경은 WU-08, 엔진 진단 계약 변경이 필요한 경우 WU-02와 조율한다. 데이터와 테스트 예제를 같은 계약에서 관리하면 자동완성·도움말·번역 간 차이를 줄일 수 있다.

## 6. 디자인·가독성·그래프·배포

| 항목 | 현재 구현·제약 | 공개판과 후속 경계 |
|---|---|---|
| 시작 화면·예제·브랜드 | 빈 수식 셀과 한 페이지 레이아웃, 명령줄, 왼쪽 선택 표시, 자체 브랜드 자산. 한글 중심 UI. | R1/R4. [문구 및 예제 표시 기준](#노트북-문구-및-예제-표시-기준) 적용. 기존 브랜드 유지. |
| 글꼴·색·테마·접근성 | 앱 기본 Malgun Gothic 10, 로컬 STIX 수식, 라이트·다크, 수식 확대 창, Qt 표준 편집·포커스. 문서 전체 확대 및 명시적 접근성 인수 시험 없음. | R4/R6. 영어·한글·수학 기호 글꼴 대체와 100%/125%/150% Windows DPI, 화면 대비·포커스 가시성·키보드 탐색·UI Automation/스크린리더 기본 레이블 확인. 수식 전용 음성 탐색은 후속. |
| 그래프 종류·정확성 | 함수 2D, 곡면 3D, 2D/3D 매개변수, 밀도·등고선. NumPy 수치 표본(곡선 1,201점, 격자 65×65), 비유한 값/일부 불연속 마스킹. 모든 표본 사이의 특이점을 감지할 수 없음. | R6. 지원 그래프별 정상·범위·정의역 오류 및 예제 검증, 사용자가 수치 시각화임을 인지. 적응형 표본·암시적 그래프·벡터장·동적 파라미터 슬라이더는 후속. |
| 그래프 상호작용·스타일 | 2D 이동/확대, 3D 회전/확대, 홈 복귀, 그래프별 선색·선형·두께·축·격자·색맵·색 막대·등고선 수준 등의 제한 옵션. 식·범위·스타일·실행 상태 저장, 화면의 회전/확대/이동은 저장되지 않음. | R1/R3. Matplotlib 도구와 명령 옵션의 도움말·발견성 개선, 색 대비 확인. 뷰 영속·스타일 UI 편집·주석 등은 후속. |
| 내보내기 및 가져오기 | `.wun` 저장·열기, 수식 원본 복사, Matplotlib NavigationToolbar 이미지 저장. 전체 노트북 PDF·HTML·LaTeX, 일반 데이터 import/export 및 타 제품 노트북 변환 없음. | R6. 이미지 저장 시 지원 확장자와 생성 파일 확인, `.wun` 저장과 이미지 저장을 UI에서 구분. 나머지 포맷 후속. |
| 설치·오프라인 | Windows x64 PyInstaller onedir ZIP. Python·Qt·Matplotlib·글꼴·연산 DLL 포함, 별도 개발환경 필요 없음. v0.2.0은 기존 호스트 검증 완료, 별도 Windows 호스트 및 네트워크 단절 확인은 PM 기록상 남아 있음. | R6. 깨끗한 Windows 호스트의 오프라인 첫 시작·글꼴 캐시·도움말·연산·그래프 저장·다른 경로/한국어 경로 확인, 라이선스와 사용 안내 포함. 다른 OS UI, 설치 프로그램·자동 업데이트는 후속. |
| 고급 확장 | C ABI/Python 브릿지와 자체 명령·세션·그래프 파이프라인. | 행렬·고차 연산 및 동적 수치 계산, 임의 확장 모듈·외부 시스템/데이터 연결, OCR/AI는 별도 기술·정확도·권한 계약과 시험 체계가 선행. 공개판 성능 회귀 및 기본 반응성은 계속 검증. |

WU 근거는 [main.py](../ui/main.py), [formula.py](../ui/formula.py), [plot.py](../ui/plot.py), [plot_widget.py](../ui/plot_widget.py), [advanced_commands.py](../ui/advanced_commands.py), [브랜드 안내](brand.md), [빌드 코드](../tools/build_windows.py), [개발 운영 규칙](development.md)이다. Wolfram의 참고 기능은 [Notebook & Interface Customization](https://reference.wolfram.com/language/guide/NotebookAndInterfaceCustomization.html.en), [Accessibility](https://reference.wolfram.com/language/guide/Accessibility.html.en), [글꼴 확대](https://reference.wolfram.com/language/howto/MakeTheFontsBiggerInMyNotebook.html), [Graphics and Sound](https://reference.wolfram.com/language/tutorial/GraphicsAndSound.html), [Graphics Options & Styling](https://reference.wolfram.com/language/guide/GraphicsOptionsAndStyling.html.en), [3D Graphics Options](https://reference.wolfram.com/language/guide/3DGraphicsOptions.html), [Graphics Importing & Exporting](https://reference.wolfram.com/language/guide/GraphicsImportingAndExporting.html.en), [Interactive Manipulation](https://reference.wolfram.com/language/guide/OptionsAndStylingForInteractiveManipulation.html)에서 확인했다. Wolfram 역시 설치·활성화 후 로컬 계산이 가능하며 온라인 서비스와 문서 설치 방식은 별도 조건이 있다. [오프라인 사용 안내](https://support.wolfram.com/72270?src=mathematica), [다운로드 선택 안내](https://support.wolfram.com/55607?src=installation-mathematica)

## 7. 분할 배정과 공개 전 인수

| 작업 묶음 | 독립 산출물 / 의존성 |
|---|---|
| WU-05 R1 | UI 동작·단축키·빈 화면·입력 도구. 공통 창 변경을 먼저 통합한 뒤 R2와 R4를 순차로 연결한다. |
| WU-05 R2 + WU-07 | 구조 모델·Qt 입력기와 원문 변환 및 실행 계약. 공통 파일 변경을 협의한 뒤 직접 편집·미적분 입력·문서 호환 회귀 단위를 나눈다. |
| WU-07 R3 | 명령 카탈로그·검증 예제의 독립 데이터/테스트. WU-05는 통합 이후 검색·도움말 창과 삽입·실행 연결. WU-04는 예제 정확도 대조. |
| WU-05 R4 + WU-07/08 | 번역·설정 기반과 UI 적용. 명령·세션 담당은 각자 소유 파일의 오류 코드·번역 키를 계약에 따라 추가하고 WU-01은 언어/도움말 자원을 패키징. |
| WU-08 R5 | 실행 번호·복원·세션 상태 계약 독립 변경. WU-05 문서 복구·상태 표시 통합, WU-04 실패 경로 검사. 엔진 오류·취소 계약 변경 시 WU-02 동참. |
| WU-04/WU-01 R6 | 회귀·사용자 과업 검증과 실제 릴리스 후보 빌드. WU-05 사용자 화면 확인 및 결함 수정, WU-06은 브랜드 변경 요구가 있을 때만 활성화, WU-00이 통합·출시 판단. |

독립 작업은 PM이 변경 소유권 확정 후 기존 담당 Worktree에 배정한다. 실제 사용자 과업은 다음 기준으로 통과 여부를 기록한다.

- 빈 노트북에서 영문/한글 IME로 각각 텍스트를 작성하고 수식 입력에 복귀, 중첩된 분수·근호·지수를 수정하고 원문과 정의역을 확인한다. 실행 결과·단계·오류를 읽고 새 셀로 이동한다.
- 도움말 검색에서 `Integrate`, `Solve`, `ParametricPlot3D` 예제를 찾아 삽입·실행한다. 모든 공개 명령 예제와 옵션이 현재 문법에 맞는지 자동 테스트한다.
- `a=5`, `a^2`, `%`, `Out[2]`와 `f[x_]:=x^2+1`을 순차 실행한다. 순서를 변경한 문서와 오류·미실행 셀이 있는 문서를 저장·재열기, 전체 실행, 미저장 복구로 검증한다. v1/v2 문서도 왕복한다.
- 영어/한국어 전환, 라이트/다크, 확대·고해상도 DPI, 작은 창, 키보드·IME 단축키 및 화면 읽기 도구의 기본 조작을 확인한다. 재시작 시 설정을 복원하고 언어 전환 후에도 계산 원문이 동일해야 한다.
- 독립 Windows 호스트에서 네트워크를 끈 채 ZIP을 풀고 실행, 연산 DLL·MathText·예제·도움말·3D 렌더·이미지 저장과 라이선스 포함을 확인한다. 일반 사용자에게 위 과업을 수행하게 하고 입력 실패·찾기 어려운 명령·오류 회복 문제를 기록한다.
- 기존 수학/ABI/Python 회귀와 Qt 테스트, 그래프 표본·문법 및 세션의 기존 시험을 유지한다. PM 기록상 D6-09C는 실제 DLL Qt 회귀 83건 및 라이트/다크 시각 검증을 통과했다. 47개 연산 대표 문서 실행은 D6-02 통합 당시 1.304초였으므로 동일 환경·입력으로 릴리스 후보의 반응성을 비교한다. 이번 조사는 구현·실측 재검증을 수반하지 않는다.

출시 범위와 신규 기능의 통합 시점은 위 기준의 실제 충족 여부와 PM 판단에 따른다.

## 8. 메서드·편집 도구 및 작업 흐름 상세 조사 (D6-12)

기준 커밋은 `eb4908f`다. WU-05(문서·그래프 도구), WU-07(명령·수식 편집), WU-08(평가·세션)이 Wolfram 공식 문서와 현재 구현을 대조했다. 사용자 캡처의 Mathematica 11.3에서는 인라인 그래프 두 개와 간결한 문서 영역을 확인했으며, 현행 공식 문서의 기능과 버전별 추가 기능을 구별한다. Mathematica 실앱에서 동일 조작을 수행한 인수시험은 아직 없다. 목표는 지원된 수학 기능에 대해 익숙한 명령·키보드·마우스 동작을 제공하며 Whales Union 자체 브랜드와 시각 디자인을 적용하는 것이다.

### 8.1 메서드 호환성 및 입력 도우미

다음은 WU-07이 실제 Whales Union DLL·세션으로 확인한 차이와 공개판 인수 목표다. 메서드 범위 확대보다 현재 지원하는 기능의 호출 계약을 우선 일치시킨다.

| 입력 과업 | 현재 결과 | 공개판 목표 |
|---|---|---|
| `Sin[Pi/2]` | 기본 연산 오류, 정규화 선택 시 1 | 일반 입력 셀에서 1 |
| `Solve[x^2==1,x]` | 오류 (`=` 지원) | `==`에 의한 등식, 기존 문서 호환, 실근 ±1 |
| `D[Sin[x],x]`, `Integrate[Sin[x],{x,0,Pi}]` | 각각 `cos(x)`, 2 | 정상 동작 유지 |
| `Plot[2x,{x,0,1}]`, `D[Sin[π*x],x]` | 묵시적 곱셈·유니코드 기호 오류 | 지원 범위의 묵시적 곱셈 및 기호 정규화 |
| `Plot[Sin[x],{x,0,Pi},Axes->False]` | 인수 오류 | 지원 그래프끼리 옵션 계약 통일, 허용값 안내 |
| `Plot[{Sin[x],Cos[x]},{x,0,Pi}]` | 오류 | 복수 곡선 및 범례, 후속 복수 출력 작업에서 검증 |
| `?Plot`, `Options[Plot]` | 오류 | 오프라인 함수 도움말 및 지원 옵션 조회 |

공식 명령 이름, 대괄호 함수 호출, 중괄호 목록·범위, `==` 등식, `=` 대입, `:=` 지연 정의, `->` 옵션을 문법 계약에 반영한다. WU의 `Factor[expr,x]` 같은 자체 지원 형식은 도움말에서 설명한다. `SetOptions`, `Show` 및 임의 그래픽 객체·언어 표현식은 후속이다. [Syntax](https://reference.wolfram.com/language/guide/Syntax.html), [Solve](https://reference.wolfram.com/language/ref/Solve.html), [Plot](https://reference.wolfram.com/language/ref/Plot.html), [Options](https://reference.wolfram.com/language/ref/Options.html)

입력 도우미의 노출 흐름은 함수 이름 일부 입력(자동완성 또는 `Ctrl+K`로 명시적 호출) → 후보 선택(Enter/Tab) → 함수 템플릿 요청(`Ctrl+Shift+K`) → 자리 편집(Tab/Shift+Tab) → 실행 순서다. 필수 인수 뒤 쉼표로 해당 함수의 옵션과 값만 제안하며, 대응 괄호 강조와 인수 오류 위치를 제공한다. 빈 셀 클릭만으로 예제와 인수 설명을 띄우지 않는다. 도움말은 함수 선택 후 F1, 후보의 도움말 동작, 검색 또는 `?함수`로 접근하고 영어·한국어 검색과 실행 예제를 지원한다. [Input Assistant](https://reference.wolfram.com/language/tutorial/UsingTheInputAssistant.html), [Function Templates](https://reference.wolfram.com/language/howto/UseFunctionTemplates.html), [Find Help on a Function](https://reference.wolfram.com/language/workflow/FindHelpOnAFunction.html)

### 8.2 편집 도구와 메뉴

메뉴의 기능 분류는 [공식 Menu Items](https://reference.wolfram.com/language/guide/MenuItems.html)를 참고하며 첫 공개판에 실제 연결할 기능을 우선한다. 화면에서 반복되는 버튼은 동일 QAction의 메뉴·단축키·문맥 메뉴로 접근하도록 정리한다.

| 메뉴 | 첫 공개판 연결 범위 |
|---|---|
| File | 새 문서, 열기, 저장, 다른 이름으로 저장, 그래프 내보내기 |
| Edit | 실행 취소·다시 실행, 복사·붙여넣기, 선택, 검색, 환경설정 |
| Insert | 입력·텍스트 셀, 분수·근호·지수·적분 등의 수식 구조 및 지원 기호 |
| Format | 기본 셀 스타일, 글꼴, 문서 확대율 등 가독성 설정 |
| Cell | 셀 선택·삽입·이동·그룹·접기, 결과만 삭제, 분할·병합 검토 |
| Graphics | 선택 그래프 조작, 크기·스타일·내보내기 |
| Evaluation | 선택·전체 실행, 제자리 평가, 안전한 대기열 중단, 세션 초기화 |
| Palettes | 요청 시 열리는 기본 수학 입력 도구 및 특수문자 팔레트 |
| Window | 문서 확대 및 도구 모음 표시 설정 |
| Help | 오프라인 명령 검색, 선택 함수 도움말, 실행 예제 |

수식 편집은 부분식에 직접 분수(`Ctrl+/`), 근호(`Ctrl+2`), 지수(`Ctrl+6` 또는 `Ctrl+^`), 아래첨자(`Ctrl+_`)를 삽입하고 `Ctrl+Space`로 상위 구조로 이동하는 경험을 기준으로 한다. `Esc`+`pi`+`Esc` 및 특수문자 팔레트, 명시적으로 선택한 적분 템플릿을 현재 커서에 삽입한다. 중첩 구조의 선택, Undo/Redo, 원문·저장 왕복, IME 및 플랫폼 키 충돌을 검증한다. 미지원 기호·행렬 구조는 계산 지원이 준비되면 연결한다. [Two-Dimensional Expression Input](https://reference.wolfram.com/language/tutorial/TwoDimensionalExpressionInput.html), [Keyboard Shortcut Listing](https://reference.wolfram.com/language/tutorial/KeyboardShortcutListing.html), [Enter Special Characters](https://reference.wolfram.com/language/workflow/EnterSpecialCharacters.html)

### 8.3 문서·그래프 조작 및 출력 표시

| 과업 | 공개판 적용 기준 |
|---|---|
| 문서 시작·셀 사이 클릭 | 입력 전 빈 화면의 불필요한 레이블·버튼 최소화. 문서 처음·중간·끝 삽입 위치에서 직접 타이핑하여 셀 생성 |
| 셀 선택·그룹 | 편집 커서와 셀 전체 선택을 구별. 입력·출력 그룹 접기·펼치기 및 범위 선택 유지. 실행 번호는 본문 주변의 작은 표기로 제공 |
| 그래프 출력 | 기본 상태에는 그래프 중심. 반복되는 Matplotlib 도구 모음 숨김, 선택·문맥 메뉴에서 이동·확대·초기화·스타일·저장에 접근 |
| 2D 그래프 | 선택 테두리 및 크기 조절 핸들, 확대·이동과 좌표 확인, 그래프 이미지 저장 |
| 3D 그래프 | 그래프 안에서 드래그로 회전, 이동·확대·초기 시점 복귀, 크기 변경. 보조키는 실제 플랫폼 시험으로 확정 |
| 복수 출력 | 함수 목록이 만드는 여러 곡선과 독립 그래프 출력의 가로·세로 배치를 구분. `DensityPlot`과 `Plot3D`를 한 출력에 배치하는 사용자가 제시한 과업을 별도 출력 모델로 검증 |
| 풀이 | 일반 실행에서 결과와 필요한 수학 조건을 표시. 풀이 제공 가능 시 `Show Steps`를 명시적으로 선택해 펼침. 출력·실행 번호를 유지 |

근거 [Notebook Interface](https://reference.wolfram.com/language/tutorial/UsingANotebookInterface.html), [Cell Groups](https://reference.wolfram.com/language/workflow/OpenAndCloseCellGroups.html), [Resize a Graphic](https://reference.wolfram.com/language/workflow/ResizeAGraphic.html), [Get Coordinates from Graphics](https://reference.wolfram.com/language/workflow/GetCoordinatesFromGraphics.html), [Rotate, Pan and Zoom 3D Graphics](https://reference.wolfram.com/language/workflow/RotatePanAndZoom3DGraphics.html), [GraphicsRow](https://reference.wolfram.com/language/ref/GraphicsRow.html), [Trace](https://reference.wolfram.com/language/ref/Trace.html), [WolframAlpha Notebook Edition](https://support.wolfram.com/48329).

### 8.4 평가와 세션 편집 도구

- `Shift+Enter`와 숫자 패드 Enter는 셀 실행, 일반 Enter는 줄바꿈. 선택 부분식의 `Ctrl+Shift+Enter` 제자리 평가는 현행 전체 실행 단축키와 충돌하므로 분리한다. 선택 범위 실행 및 출력만 삭제·입력 재사용·Undo를 검증한다. [Evaluate in Place](https://reference.wolfram.com/language/ref/menuitem/EvaluateInPlace.html), [Keyboard Shortcuts](https://reference.wolfram.com/language/tutorial/KeyboardShortcutListing.html)
- `a=5;`는 정의하고 화면 출력을 억제, `a^2`는 25를 반환한다. `f[x_]:=x^2`도 정의 성공 시 별도 출력 없이 실행한다. 화면 출력의 존재와 이력·저장 상태를 별도로 관리하고 기존 `Out[n]` 계약과 호환 검증을 수행한다. [Suppress Output](https://reference.wolfram.com/language/workflow/DoAComputationWithoutDisplayingOutput.html), [SetDelayed](https://reference.wolfram.com/language/ref/SetDelayed.html)
- 재평가는 최신 출력으로 교체하고 오류·실행 중·저장된 결과를 구분한다. 전체 실행과 명시적 세션 초기화 후 실행을 분리한다. 문서 재열기 시 저장된 출력 및 그래프를 보존하고 커널 재구성 정책은 R5에서 확정한다. 이전 결과 참조가 그래프·오류를 만나는 경우 스칼라 참조 계약을 명시한다. [Evaluation Menu](https://reference.wolfram.com/language/guide/EvaluationMenu.html), [Use Previous Outputs](https://reference.wolfram.com/language/howto/UsePreviousOutputsInAComputation.html), [Quit](https://reference.wolfram.com/language/ref/Quit.html)

11.3과 현행 버전을 구분할 항목은 저장된 In/Out 라벨(11.3), 다국어 Code Captions(11 계열), Drawing Tools에서 Canvas로 전환(13.3), 결과 셀 참조 제안(14.1)이다. 한국어 메뉴와 도움말의 완전한 현지화 여부 및 11.3의 모든 그래프 단축키는 직접 확인되지 않았다. WU의 영어 기본 및 한국어 전환은 독립적인 제품 요구사항이다. [11.3 변경](https://reference.wolfram.com/language/guide/SummaryOfNewFeaturesIn113.html), [Code Captions](https://www.wolfram.com/language/11/user-interface-enhancements/multilingual-code-captions.html), [Drawing Tools](https://reference.wolfram.com/language/tutorial/InteractiveGraphicsPalette), [14.1 발표](https://blog.wolfram.com/2024/07/31/yet-more-new-ideas-and-new-functions-launching-version-14-1-of-wolfram-language-mathematica/).

### 8.5 구현 순서 및 인수

| 순서 | 담당 | 인수 기준 |
|---|---|---|
| 1 | WU-05, WU-08 | 문서 직접 삽입, 도구·풀이 기본 표시 축소, 기존 단축키 충돌 해소 및 결과 보존 |
| 2 | WU-07, WU-02 및 WU-04 | 8.1의 기본 메서드 문법·옵션 차이 해결, 기존 문서·엔진 정확도 회귀 |
| 3 | WU-05, WU-07 | 중첩 수식/심볼/템플릿 편집, 메뉴·팔레트·실행 가능한 오프라인 도움말 |
| 4 | WU-05, WU-07, WU-08 | 2D·3D 선택·크기·마우스 조작, 반복 도구 숨김, 복수 곡선·복수 그래프 출력 |
| 5 | WU-08, WU-05 | 평가·출력 억제·세션/복구·오류 계약 검증 |
| 6 | WU-05, WU-01, WU-04, WU-00 | 영어/한국어 설정, 접근성, 오프라인 인수 및 패키징 |

R1–R6의 공통 기준을 위의 조작 시험으로 구체화한다. 독립 작업은 병행할 수 있으며 공통 UI 변경은 WU-05 통합 순서에 따른다. 행렬·복소수·고급 연산, 자유 도형 편집, 전체 Wolfram 언어 호환, AI 등의 범위는 후속 릴리스로 관리한다.

## 9. Mathematica 그래프 차이 조사와 개선 계획

WU-00이 동일 입력과 조작을 재현하는 기준을 관리한다. WU-07은 명령·옵션 해석, WU-08은 세션·저장·결과 참조, WU-05는 그래프 표시·마우스·키보드 조작, WU-04는 좌표·정의역·재실행 회귀를 담당한다.

1. **사례 확보.** 사용자가 입력한 수식, 기대 결과 및 캡처를 우선 사용한다. 원문, 실행 순서, 기준 버전, OS, 화면 배율, 데이터 범위, 실제 결과를 기록한다. 테스트할 수 있는 Mathematica 버전과 참고용 11.3 캡처를 구분한다. 실앱 비교가 어려우면 공식 문서에 근거를 표시하고, Mathics3는 별도의 명령 동작 참고로 기록한다.
2. **같은 과제로 비교.** 먼저 평가 성공 여부와 의미를 비교한다. 회전·저장 등 UI 과제는 동일 순서로 실행하고 느린 경우에만 P5 성능 목록에 등록한다.
3. **원인 확인 및 배정.** 구문 해석, 세션 치환, 표본 계산, 렌더러 조작 및 문서 복원 경계를 추적한다. 기존 지원 명령에서 출력이 잘못되거나 사용자 작업을 막으면 첫 공개판 결함으로 우선 검토한다. 새 기하 객체·합성·스플라인은 필요한 결과 모델과 인수 사례를 정리해 후속 범위에서 평가한다.
4. **수정 확인.** 재현 입력을 회귀 검사에 남기고 결과에 맞는 기준을 확인한다. 연산은 값·정의역·표본을, 조작은 키 입력·마우스 드래그·내보내기·재열기 동작을 검증한다. 수정별 커밋과 실행 결과를 PM에 보고한다.

| 우선 조사 과제 | 비교 방법과 합격 기준 |
|---|---|
| 함수 정의 → 미분 → 그래프 | 같은 셀 순서로 실행. 미분식과 대표 좌표가 일치하고 `Out[n]`으로 그래프를 그릴 수 있는지 확인. 저장·재열기 후 이전 결과 참조 재시험 |
| 나선과 구체, 두 개의 3D 곡선 | 개별 3D 그래프 나열과 한 축에 겹친 합성을 별도 사례로 둔다. 합성은 축 범위·투영·카메라 공유, 독립 스타일, 한 출력 저장을 비교 |
| 문자열처럼 이어지는 매개곡선 | 먼저 각 단어를 독립 셀로 표시한다. 입력 한도와 표본 정확도, 제어점 보간의 필요성을 확인하고 합성과 독립적으로 판단 |
| 복수 곡선의 범례 | `Plot[{Sin[x],Cos[x]},{x,0,Pi},PlotLegends->None]`에서 범례가 숨겨지고 `Automatic`에서는 나타나야 한다. `80818f1`에서는 `None`으로 실행해도 수식 라벨 두 개가 남는 결함을 재현했다. |
| 그래프 조작과 출력 | 초기 보기, 회전·이동·확대·크기 조절, 보기 복구, 이미지 저장을 화면과 동작으로 검증. 메뉴 위치와 마우스·키보드 접근 경로를 기록 |
| 불연속 및 해상도 | `Plot[Tan[x],{x,-Pi,Pi}]`처럼 특이점이 있는 입력과 매끄러운 곡면을 비교. 특이점을 가로지르는 잘못된 선과 표본 해상도 차이를 기록 |

공식 기준은 [GraphicsRow](https://reference.wolfram.com/language/ref/GraphicsRow.html), [Show](https://reference.wolfram.com/language/ref/Show.html), [Rotate, Pan and Zoom 3D Graphics](https://reference.wolfram.com/language/workflow/RotatePanAndZoom3DGraphics.html)를 사용한다.

v0.6.0에서 `Show[Plot3D[x+y,{x,0,1},{y,0,1}],ParametricPlot3D[{t,t,2t},{t,0,1}],PlotRange->All]`은 하나의 3D 좌표축에 곡면과 곡선을 표시한다. 동일 차원의 그래프 명령에 한해 개별 인수와 목록을 지원한다. 기본 범위는 첫 그래프의 범위를 사용하며, 혼합 차원과 그래프 이력 참조는 Whales Union에서 `INVALID_REQUEST`다. 명령과 렌더러를 회귀 테스트했으며 Mathematica 실앱 동작 및 공식 오류 이름 대조는 미확인이다. [Show](https://reference.wolfram.com/language/ref/Show.html)

저장 그래프 회귀 테스트는 `Notebook`의 `BoxData`에서 두 점 이상으로 이뤄진 `LineBox`의 2D·3D 정적 위치를 읽고 `.wun`을 다시 열어 확인한다. 정적 좌표만 읽으며 압축·동적 자료는 미지원 출력 개수에 포함한다. Wolfram 문서는 그래프의 상자 표현과 2D·3D 좌표 개념을 확인하는 근거다. 상자 심볼별 전용 페이지와 Mathematica 실앱에서 저장한 파일 대조는 미확인이다. [Notebook](https://reference.wolfram.com/language/ref/Notebook) · [ToBoxes](https://reference.wolfram.com/language/ref/ToBoxes.html) · [Line](https://reference.wolfram.com/language/ref/Line.html)

v0.6.1에서는 [Plot3D](https://reference.wolfram.com/language/ref/Plot3D.html)의 여러 높이 함수와 [ParametricPlot3D](https://reference.wolfram.com/language/ref/ParametricPlot3D.html)의 좌표 목록을 같은 축에 그린다. 재현은 [인라인 예제](../ui/examples/inline-graphs.wun)를 사용한다. 빈 목록·잘못된 좌표 차원·합계 6개 초과는 WU 범위 밖이다. [GraphicsRow](https://reference.wolfram.com/language/ref/GraphicsRow.html)의 나란히 배치에서 좁은 창 줄바꿈은 WU의 화면 처리다. [Line](https://reference.wolfram.com/language/ref/Line.html)과 [Graphics3D](https://reference.wolfram.com/language/ref/Graphics3D.html)는 분리된 선과 공간 좌표 해석의 근거다.

v0.6.1의 `.nb` 사본은 [Notebook](https://reference.wolfram.com/language/ref/Notebook.html)과 [CellGroupData](https://reference.wolfram.com/language/ref/CellGroupData.html)의 원본 그룹과 셀 옵션을 보존한다. [Editable](https://reference.wolfram.com/language/ref/Editable.html)이 제한한 셀과 내부 주석이 있는 셀의 변경은 사본 내보내기 전에 차단한다. 수정한 입력의 기존 출력에는 [CellTags](https://reference.wolfram.com/language/ref/CellTags.html)로 WU의 재계산 안내를 표시한다.

v0.6.2는 [GraphicsComplex](https://reference.wolfram.com/language/ref/GraphicsComplex.html)의 1부터 시작하는 좌표 참조와 [Polygon](https://reference.wolfram.com/language/ref/Polygon.html)의 꼭짓점 목록을 사용한다. 압축 숫자 배열은 관찰된 실수·정수 형식만 지원한다. [DynamicModuleBox](https://reference.wolfram.com/language/ref/DynamicModuleBox.html)와 [InterpretationBox](https://reference.wolfram.com/language/ref/InterpretationBox.html)는 저장된 표시 부분만 읽는다. 이를 직접 구성한 회귀식에서 미리보기 표시를 검증했고, 동적 평가가 필요한 실제 예제는 미표시 출력으로 남겼다. [노트북 회귀 테스트](../ui/test_wolfram_notebook.py)

v0.6.2에서 공개 `.nb` 샘플 6개 중 5개를 열고, 입력 하나만 고쳐 만든 사본에서 저장 출력 개수와 표시 가능한 그래프가 유지되는지 확인했다. `.wun`에 저장한 원본과 편집 없이 내보낸 `.nb`는 원본 바이트와 같았다. [lineintegrals.nb](https://github.com/hsearles/Calculus/blob/b0e811d3dc1496e92343efdf1db9f3669c7b07c0/lineintegrals.nb)에서 2D 그래프 3개와 855면짜리 3D 곡면 3개를 표시했다.

v0.6.3에서 [kkt-conditions.nb](https://github.com/adam-rumpf/mathematica-class-demonstrations/blob/521aef9f2386760d1db899a8e2f5cf2da2f7d666/calc-diffeq-analysis/kkt-conditions.nb)의 구분자 중첩 깊이 68이 기존 한도 64를 초과하는 문제를 확인했다. 새 한도 96과 한도 초과 거부를 회귀 테스트로 검증했다. 실제 샘플 6개를 Whales Union에서 열고 `.wun` 및 편집한 `.nb` 사본을 재열기했다. KKT 예제는 27개 셀을 가져오며 정적 미리보기가 없는 동적 출력 1개는 미표시 안내와 함께 원본에 보존한다. Mathematica 앱에서 WU 사본을 다시 여는 실앱 대조는 미확인이다. [Wolfram BoxData](https://reference.wolfram.com/language/ref/BoxData.html) · [RowBox](https://reference.wolfram.com/language/ref/RowBox.html) · [노트북 회귀 테스트](../ui/test_wolfram_notebook.py)

Whales Union `80818f1`에서 `f[x_]:=x^3` → `D[f[x],x]` → `Plot[Out[2],{x,-2,2}]`를 실행했다. 그래프 표본이 (3x^2)와 일치했고 저장·재열기 뒤에도 복원됐다. 탄젠트 특이점은 간격으로 나타났고 `Show` 입력은 미지원으로 반환됐다. Mathematica 실앱 대조 결과는 별도 실행 후 기록한다.

## 10. 첫 공개판 문법 호환 조사와 후속 업데이트 분류

v0.3.0 배포 후보를 확정하기 전에 오프라인 도움말에 공개한 명령을 조사한다. 먼저 `Plot`, `Plot3D`, `ParametricPlot3D`, `DensityPlot`의 자주 쓰는 옵션을 보고, `Solve`, `D`, `Integrate` 및 함수 정의·이전 결과 참조로 확대한다.

1. 공식 문서의 호출 형식과 옵션 값, 사용자 제보의 재현 수식을 수집한다. 원문 입력, 출처·버전, 실제 출력, 기존 WU 문법 및 저장 문서 영향, 검증 환경을 명령별로 기록한다. Mathematica 실앱에서 검증한 결과와 문서만 확인한 사례를 구분한다.
2. Mathematica 원문을 수정 없이 입력해 기본 호출, 인수 형태, 옵션의 의미, 결과·정의역, 저장·재열기를 시험한다. 결과는 **그대로 동작**, **대체 문법 필요**, **의미 차이**, **미지원**, **실앱 확인 대기**로 기록한다. WU-07은 명령과 옵션, WU-05는 도움말·화면, WU-08은 저장·세션, WU-04는 결과 회귀를 검증한다.
3. 아래 기준에 따라 분류하고 PM이 첫 공개판 범위를 확정한다. 통과한 Mathematica 문법을 영어·한국어 도움말과 새 예제의 기본으로 쓰고, 기존 WU 옵션으로 저장된 문서는 계속 열고 실행할 수 있게 한다. 대체 문법과 제한은 각 명령 도움말에서 볼 수 있게 한다.

| 분류 | 판정 기준과 조사 예시 |
|---|---|
| 첫 공개판 우선 검증·수정 | 현재 공개 기능에서 입력이 실패하거나 결과 의미가 다를 때. 예를 들어 원통 나선의 기본 호출, 지원 중인 색·두께를 표현하는 `PlotStyle -> Directive[Blue, AbsoluteThickness[3]]` 호환, `PlotLegends->None`의 표시 결과. 개선 후 공식형 예제와 기존 WU 문서를 함께 검증한다. |
| 첫 공개 이후 업데이트 후보 | 새 입력 형식, 그래픽 객체 또는 렌더링 기능이 필요한 경우. 예를 들어 두 매개변수를 받는 `ParametricPlot3D` 곡면, `Show`를 통한 3D 겹쳐 그리기, 스플라인, 고급 스타일·축 설정. 조사 단계에서 필요한 결과 모델·의존성·대표 과업을 기록하고 릴리스 번호는 별도로 확정한다. |
| v1.0 이후 확정 범위 | 외적과 외적을 이용한 넓이, 벡터장, 복소수. 기존 [제품 범위](architecture.md#제품-목표)를 따른다. |

배포 전 산출물은 지원 명령·옵션별 대조 결과, 출시 전 수정 목록, 후속 후보별 사례와 선행 작업, 검증한 도움말 예제다. 미확인 동작은 호환으로 판정하지 않는다. 그래프 조작의 상세 재현 절차는 [9절](#9-mathematica-그래프-차이-조사와-개선-계획)을 따른다. [ParametricPlot3D](https://reference.wolfram.com/language/ref/ParametricPlot3D.html), [PlotStyle](https://reference.wolfram.com/language/ref/PlotStyle.html), [PlotLegends](https://reference.wolfram.com/language/ref/PlotLegends.html)

### 10.1 첫 대조 결과

기준 `d36f2de`, Windows Release DLL 및 노트북 세션. 현행 Wolfram 공식 문서의 호출 형태에 맞춰 구성한 96개 입력과 기존 WU 표기 4개를 실행했다. **41개는 실행, 7개는 출력 의미 또는 반환 형식 차이, 48개는 입력 거부·지원 범위·이력 참조 제한**이었다. WU 표기 4개도 실행됐다. 문제를 드러내는 입력을 의도적으로 많이 포함했으므로 전체 호환율로 사용하지 않는다. 시험은 명령 해석·평가 결과를 중심으로 했다. Mathematica 실앱 대조와 [11.3 보관 문서](https://reference.wolfram.com/legacy/language/v11.3/) 확인은 대기 상태다.

| 조사 대상 | Whales Union에서 확인한 동작 | 공개판 판단 제안 |
|---|---|---|
| 그래프 기본 및 옵션 | 6종 기본형과 `Axes->False` 각각 실행. 6종 모두 `PlotRange->All` 거부. `ParametricPlot3D[{Cos[t],Sin[t],t/(2*Pi)},{t,0,10*Pi}]`는 5회 감기는 나선이지만 `PlotStyle->Directive[Blue,AbsoluteThickness[3]]` 추가 시 거부 | 첫 단계로 기존 선 색·두께에 대응하는 [PlotStyle](https://reference.wolfram.com/language/ref/PlotStyle.html)과 [AbsoluteThickness](https://reference.wolfram.com/language/ref/AbsoluteThickness.html) 해석 검증. 기존 `LineColor`, `LineWidth` 문서도 회귀 검사 |
| 범례 | 복수 곡선 `Plot[{Sin[x],Cos[x]},{x,0,Pi}]`에서 기본·`PlotLegends->None`·`Automatic` 모두 범례 2개. 단일 곡선의 `None`은 범례 0개 | 첫 공개 전 수정 권장. [기본값과 명시적 None](https://reference.wolfram.com/language/ref/Plot.html)은 숨김, Automatic은 표시. 나선 기본·WU 스타일 및 범례 4건은 Qt 렌더링과 저장·재열기까지 확인 |
| 방정식 | `Solve[x^2==1,x]`는 두 실근을 규칙 목록 대신 근 목록으로 출력. `Solve[x^2+1==0,x]`는 실근 없음. `Reals`를 명시한 3인수 호출 거부 | [Solve](https://reference.wolfram.com/language/ref/Solve.html)의 기본 복소수 해석과 차이가 있다. 첫 공개 전 실근 전용 안내와 명시적 실수 인수 처리를 검토하고, 복소수 연산은 기존 제품 일정에 따른다 |
| 대수·미적분 | 전개·이차식 인수분해, 기본 미분과 정적분 성공. `D[x^3,{x,2}]`, `D[x*y,x]`, `Factor[x^3-1]` 거부. `Integrate[1/x,x]`는 실수 조건 `x != 0`과 `log(abs(x))` 출력 | 고계미분 문법과 다변수·고차 엔진 확장을 구분한다. 실수 적분의 정의역 명시를 유지한다. [D](https://reference.wolfram.com/language/ref/D.html), [Factor](https://reference.wolfram.com/language/ref/Factor.html), [Integrate](https://reference.wolfram.com/language/ref/Integrate.html) |
| 정의·출력 참조 | 새 문서에서 `f[x_]:=x^3` → `D[f[x],x]` → `Plot[Out[2],{x,-2,2}]` → `%` → `Out[3]` 순으로 실행. 정의 본문이 출력되고 그래프 다음 `%`는 `3*x^2`를 반환하며 `Out[3]`은 거부된다. 별도 숫자 이력에서 `%`와 양수 `Out[n]`은 실행 | 직전 그래프 대신 과거 수식을 조용히 참조하는 동작은 공개 전 우선 검토. 그래프 객체 참조를 지원하기 전에는 제한을 설명하고 이력 의미를 명시한다. [Out](https://reference.wolfram.com/language/ref/Out.html), [SetDelayed](https://reference.wolfram.com/language/ref/SetDelayed.html) |
| 표시·합성 | [GraphicsRow](https://reference.wolfram.com/language/ref/GraphicsRow.html)는 나란히 배치 성공. 복수 3D 매개곡선, 2매개변수 곡면, [Show](https://reference.wolfram.com/language/ref/Show.html) 합성은 거부 | 후속 후보. 한 축에 여러 곡선을 표시하려면 공통 좌표계·곡선 목록부터 구현하고, 곡면 표본과 그래픽 객체 합성은 각각 독립 검증 |

재시험 때는 소스 입력을 고정하고, 각 세션 예제는 실행 이력이 빈 문서에서 시작한다. 그래프는 대표 표본과 축·범례의 실제 표시 상태를 확인한다. 앱에서 실행된 입력도 Wolfram과 같은 표현·정밀도·스타일을 보장하는 것으로 해석하지 않는다.

### 10.2 첫 우선 수정과 재시험

같은 100건을 Windows Release DLL과 Qt 오프스크린 렌더러로 재실행했다. 기존에 거부했던 곡선 스타일 7건, 실수 정의역 2건과 음수 이력 참조 1건이 새로 실행됐다. 실행된 61건에는 WU 전용 표기 4건과 지원 범위가 다른 사례가 포함된다. 나머지 39건에 셀 진단이 표시되며 이 중 2건은 이전 수식으로 건너뛰는 동작을 막은 결과다. 이 수치는 Mathematica 일치율을 뜻하지 않는다.

| 우선순위 | 재현 결과 및 후속 조건 |
|---|---|
| 배포 전 오판 방지 | `%`와 `Out[-1]`은 직전 시도만 본다. 그래프를 스칼라로 사용하면 WU-E102로 중단한다. 복수 곡선 범례는 기본·None에서 숨기고 Automatic에서 표시한다. `Solve[x^2+1==0,x,Reals]`는 실근이 없음을 알리며, 기본 두 인수도 실수 범위다. 규칙 목록·복소수 해·그래픽 객체 참조에는 차이가 남는다. |
| 배포 전 지원 문법 | [곡선 스타일](ui.md#2d3d-그래프-d7)은 단색과 지원 두께의 Directive를 받는다. 기존 자체 표기와 함께 저장·복원을 검사했다. [조사 도구](development.md#공식-명령-문법-대조)는 확인할 URL과 인수 형태를 정리한다. 옵션 의미는 실제 평가로 검증한다. |
| 배포 후 후보 | PlotRange, GridLines, 다양한 범례 및 스타일 목록, 고계·다변수 미분, 3D 합성·매개변수 곡면의 범위와 선행 작업을 검토한다. 기존 v1.0 이후 범위는 유지한다. |

### 10.3 현행 공식 문서 대조 (D6-17A)

검토일 2026-12-26, WU 기준 `98837dd`. 현행 Wolfram Language Reference 본문의 호출 형식과 아래에 지정한 절을 확인했다. 11.3 보관 페이지는 열리지 않아 해당 버전의 동작은 미확인이다. Wolfram 결과는 공식 문서에 근거한 기대값이며 Mathematica 실앱으로 실행하지 않았다. WU 결과는 Windows Release DLL과 노트북 세션으로 확인했다. 각 화살표는 새 세션의 순차 셀 실행을 뜻한다.

| 항목 | 최소 재현과 WU 결과 | 현행 공식 근거와 판정 |
|---|---|---|
| 직전·절대 출력 | `2+3` → `9` → `%` → `Out[-2]`는 각각 5, 9, 9, 9. 이어 `Out[80]`은 `INVALID_REQUEST` 및 WU-E102 | Scope와 Properties & Relations. `%`와 `Out[-1]`은 직전 출력, `Out[n]`은 지정 출력, 아직 없는 양수 번호는 미평가 상태로 남는다. 없는 번호의 WU 진단은 자체 동작. [Out](https://reference.wolfram.com/language/ref/Out.html) |
| 그래프·실패 뒤 이력 | `2+3` → `Plot[x,{x,0,1}]` → `%` → `Out[1]`에서 그래프 뒤 WU-E102, 마지막 5. 그래프 자리에 `1/0`을 넣으면 WU-E201 → WU-E102 → 5 | Details와 Properties & Relations. WU는 시도별 번호를 저장하고 그래프·실패의 스칼라 재사용을 막는다. Wolfram의 그래픽 객체 참조 및 메시지가 발생한 개별 출력의 동작은 별도 검증 대상이다. [Out](https://reference.wolfram.com/language/ref/Out.html), [Plot](https://reference.wolfram.com/language/ref/Plot.html) |
| 정의 셀 출력 | `f[x_]:=x^2` → `%` → `f[3]`에서 WU는 본문 `x^2`를 표시하고 참조에는 WU-E102, 함수 호출에는 9 반환 | Details. 성공한 Wolfram 지연 정의는 `Null`을 반환한다. WU의 본문 표시는 첫 배포 범위의 출력 차이로 기록한다. [SetDelayed](https://reference.wolfram.com/language/ref/SetDelayed.html) |
| `Solve`와 정의역 | `Solve[x^2==4,x,Reals]`는 WU 근 목록 -2, 2. `Solve[x^2+1==0,x,Reals]` 및 두 인수형은 `NO_REAL_ROOTS`. `Complexes` 명시형은 WU-E103 | Details. 세 인수 실수형의 해 집합은 일치한다. Wolfram은 해가 없으면 빈 목록, 해가 있으면 치환 규칙 목록을 반환한다. 기본 등식의 복소수 해석과 WU 실수 전용 기본값은 다르다. WU의 단일 `=` 입력은 자체 문법이며 Wolfram에서 `=`는 대입이다. [Solve](https://reference.wolfram.com/language/ref/Solve.html), [Reals](https://reference.wolfram.com/language/ref/Reals.html), [Set](https://reference.wolfram.com/language/ref/Set.html) |
| `PlotStyle` | `Plot[x,{x,0,1},PlotStyle->Directive[Blue,AbsoluteThickness[3]]]`에서 파란색·3pt. 같은 두께를 5로 바꾸거나 복수 곡선에 `PlotStyle->{Blue,Red}`를 쓰면 WU-E103 | Details. 합성 지시어와 포인트 단위가 일치한다. 0.5~4pt는 WU 제한이며 Wolfram은 곡선별 순환 스타일과 곡면 스타일도 지원한다. [PlotStyle](https://reference.wolfram.com/language/ref/PlotStyle.html), [Directive](https://reference.wolfram.com/language/ref/Directive.html), [AbsoluteThickness](https://reference.wolfram.com/language/ref/AbsoluteThickness.html) |
| `PlotLegends` | `Plot[{x,x^2},{x,0,1}]`과 명시 `None`은 숨김. `Automatic`은 표시. `"Expressions"`는 WU-E100 | Details 및 Basic Examples. 숨김·표시 동작이 일치한다. `Automatic`의 라벨 내용은 별도 의미 비교 대상이다. Wolfram의 `"Expressions"` 지원과 WU의 일반 입력 진단은 배포 전 도움말·오류 분류 확인 대상이다. [Plot](https://reference.wolfram.com/language/ref/Plot.html), [PlotLegends](https://reference.wolfram.com/language/ref/PlotLegends.html) |
| 오류 코드와 범위 | `Plot[x,{x,0,1}]`은 성공, 상한을 `Automatic`으로 바꾸면 `INVALID_REQUEST` 및 WU-E100. `Sqrt[-1]`은 `ENGINE_ERROR` 및 WU-E202 | 공식 `General::plln` 문서는 실숫값으로 평가되지 않는 플롯 끝점을 다룬다. WU-E100은 여러 입력 오류에 쓰이므로 일대일 코드 대응은 미확인이다. WU-E202는 자체 실수 범위 제한이다. `Symbol::tag`는 공식 메시지 이름이다. [General::plln](https://reference.wolfram.com/language/ref/message/General/plln.html), [MessageName](https://reference.wolfram.com/language/ref/MessageName.html), [Sqrt](https://reference.wolfram.com/language/ref/Sqrt.html) |

#### 도움말 26개와 그래프 옵션

현행 문서의 Usage 및 Details에 있는 기본 호출과 WU 도움말 범위를 대조했다. Wolfram과 식별자가 직접 대응하는 도움말 22개, 세션 표기 4개다. 도움말의 예제 실행과 범위 밖 입력의 판단은 각각 위 표와 기존 도움말·세션 회귀 테스트를 따른다.

| 항목 | 공식 호출 대비 WU 범위와 차이 | 출처 |
|---|---|---|
| 대수·미적분 5개 | `Expand[expr]`, `Factor[expr]`, `Solve[eq,x,Reals]`, `D[expr,x]`, `Integrate[expr,x]` 및 유한 구간형을 지원 범위 내에서 사용한다. `Factor[t^2-4,t]`는 WU에서 성공하는 자체 변수 지정이다. `D[t^4,{t,2}]`는 현행 공식 호출이며 WU에서는 WU-E100. 적분에는 WU의 실수 및 연속성 제약이 적용된다. | [Expand](https://reference.wolfram.com/language/ref/Expand.html), [Factor](https://reference.wolfram.com/language/ref/Factor.html), [Solve](https://reference.wolfram.com/language/ref/Solve.html), [D](https://reference.wolfram.com/language/ref/D.html), [Integrate](https://reference.wolfram.com/language/ref/Integrate.html) |
| 그래프 7개 | 단일·복수 2D 함수 그래프, 단일 3D 곡면·매개곡선, 밀도·등고선, `GraphicsRow[{g1,g2}]` 기본 호출을 확인했다. 복수 매개곡선·두 매개변수 곡면은 별도 범위다. 중괄호로 그래프만 묶으면 Wolfram에서는 목록이며 WU는 한 그래프 그룹으로 표시한다. | [Plot](https://reference.wolfram.com/language/ref/Plot.html), [Plot3D](https://reference.wolfram.com/language/ref/Plot3D.html), [ParametricPlot](https://reference.wolfram.com/language/ref/ParametricPlot.html), [ParametricPlot3D](https://reference.wolfram.com/language/ref/ParametricPlot3D.html), [DensityPlot](https://reference.wolfram.com/language/ref/DensityPlot.html), [ContourPlot](https://reference.wolfram.com/language/ref/ContourPlot.html), [GraphicsRow](https://reference.wolfram.com/language/ref/GraphicsRow.html) |
| 기본 함수 10개 | 삼각·역삼각 함수는 라디안 단일 인수 기준이다. `Sqrt`·`Log`·역삼각 함수는 WU 실수 범위가 적용된다. `Log[b,z]`와 `ArcTan[x,y]`는 공식 추가 형식이다. `Abs[-2]`는 Wolfram에서 2, WU 기호 계산에서 WU-E205. WU 그래프와 `Log[Abs[…]]`에 절댓값을 사용할 수 있다. | [Sin](https://reference.wolfram.com/language/ref/Sin.html), [Cos](https://reference.wolfram.com/language/ref/Cos.html), [Tan](https://reference.wolfram.com/language/ref/Tan.html), [Sqrt](https://reference.wolfram.com/language/ref/Sqrt.html), [Exp](https://reference.wolfram.com/language/ref/Exp.html), [Log](https://reference.wolfram.com/language/ref/Log.html), [Abs](https://reference.wolfram.com/language/ref/Abs.html), [ArcSin](https://reference.wolfram.com/language/ref/ArcSin.html), [ArcCos](https://reference.wolfram.com/language/ref/ArcCos.html), [ArcTan](https://reference.wolfram.com/language/ref/ArcTan.html) |
| 세션 4개 | 변수 대입 `a=5`, 지연 정의 `f[x_]:=x^2`, `%`, `Out[n]`의 기본 형식에 공식 근거가 있다. `f(x)=expr`은 자체 별칭이다. 정의·실패·그래프 뒤 참조 차이는 위 표를 따른다. | [Set](https://reference.wolfram.com/language/ref/Set.html), [SetDelayed](https://reference.wolfram.com/language/ref/SetDelayed.html), [Pattern](https://reference.wolfram.com/language/ref/Pattern.html), [Out](https://reference.wolfram.com/language/ref/Out.html) |
| 그래프 옵션 | 직접 대응하는 옵션은 `Axes`의 불리언, 위 표의 `PlotStyle`·`PlotLegends` 지원 일부다. `Grid`, `LineColor`, `LineStyle`, `LineWidth`, `ColorMap`, `ColorBar`, `Levels`는 WU 옵션이다. 대응 기능 참고용 공식 옵션과 값·단위·기본값은 별도다. 예를 들어 `ContourPlot[x+y,{x,0,1},{y,0,1},Levels->4]`의 공식 대응 개념은 `Contours->4`이며 동일한 표본과 눈금을 보장하지 않는다. | [Axes](https://reference.wolfram.com/language/ref/Axes.html), [GridLines](https://reference.wolfram.com/language/ref/GridLines.html), [PlotStyle](https://reference.wolfram.com/language/ref/PlotStyle.html), [ContourStyle](https://reference.wolfram.com/language/ref/ContourStyle.html), [ColorFunction](https://reference.wolfram.com/language/ref/ColorFunction.html), [BarLegend](https://reference.wolfram.com/language/ref/BarLegend.html), [Contours](https://reference.wolfram.com/language/ref/Contours.html) |

현재 Windows Release를 빌드해 `ctest --preset windows-release` 10건과 해당 DLL의 Qt 오프스크린 `python -B -m unittest discover -s ui -q` 123건을 통과했다. 공식 문서 조사 도구 테스트 6건도 통과했다. D6-17B 우선 검증은 잘못된 결과 참조 방지, 실수 전용 `Solve` 범위, `PlotLegends` 입력과 플롯 끝점 오류의 도움말 및 진단이다. 100건 재실행과 첫 배포 승인 판정은 후속으로 진행한다.

### 10.4 첫 공개 범위 회귀 (D6-17B)

10.2의 원본 CSV 100건을 번호와 세션 순서를 유지해 Windows Release DLL 및 Qt 오프스크린 캔버스에서 재실행했다. 변경 전후 모두 스칼라 성공 26, 그래프 32, 그래프 묶음 1, 실근 없음 2, 입력 거부 34, 연산 오류 5건이었다. 성공한 스칼라 식과 100건의 상태·진단 코드에 이전 시험과 같은 결과를 확인했다. 이 집계에는 의도된 범위 밖 입력과 WU 전용 문법이 포함된다.

- 단일 `PlotStyle` 지시어가 모든 곡선에 적용되도록 수정했다. `Plot[{x,x^2},{x,0,1},PlotStyle->Red]`에서 두 선이 모두 빨간색이다. 옵션 생략 또는 기존 `LineColor`의 색 순환을 유지했다. [PlotStyle · Details](https://reference.wolfram.com/language/ref/PlotStyle.html)
- `PlotLegends->"Expressions"`는 선택 가능한 WU 값 `None`과 `Automatic`을 안내하는 WU-E103으로 분류한다. `Plot[x,{x,0,Automatic}]`은 실수 상수식이 필요한 끝점을 WU-E104로 안내한다. 두 코드는 WU 자체 진단이다. [PlotLegends · Details](https://reference.wolfram.com/language/ref/PlotLegends.html), [General::plln · Details](https://reference.wolfram.com/language/ref/message/General/plln.html)
- 그래프·실패 결과를 이전 스칼라로 건너뛰지 않는 이력 처리와 성공한 절대 번호 참조, `Solve[…,Reals]`의 실근 결과와 복소수 미지원 안내를 확인했다. 기존 지원 범위에서 새로 확인된 연산 오답·실행 중단은 없다. [Out](https://reference.wolfram.com/language/ref/Out.html), [Solve](https://reference.wolfram.com/language/ref/Solve.html)

### 10.5 WU-09 구현 범위와 연결 시험

2026-12-26 · 기준 `1e8aa21` · Windows Release DLL. [조사 기록](../tools/reference_reviews.json)의 키는 공식 참조 심볼이다. `python -B tools/reference_queue.py --report`로 항목별 공식 링크와 WU 자체 요약을 조회한다. 현행 호출 구조는 10.3을 재사용했고 현행 문서의 주요 조건을 추가 확인했다. Mathematica 실앱과 11.3은 미확인이다. 이 기록은 첫 조사 범위이며 개별 기능의 전체 호환 판정은 별도다.

| 범위 | WU 재현과 관찰 | 다음 단계에서 확인할 차이 |
|---|---|---|
| 명령과 세션 | 도움말의 26개 예제를 각 새 세션으로 실행했다. 두 이력 예제에는 먼저 `2+3`을 실행했다. `%`와 `Out`은 하나의 [Out](https://reference.wolfram.com/language/ref/Out.html) 페이지로 묶는다. [도움말 테스트](../ui/test_help_catalog.py) | 26개 표기가 공식 페이지 25개에 연결된다. 각 명령의 다른 호출 형태는 따로 대조한다. |
| 정의 → 미분 → 그래프 | 새 문서에서 `g[t_]:=t^3+2*t` → `D[g[t],t]` → `Plot[Out[2],{t,-2,2}]`. 함수 정의가 이력 1번을 차지하고 2번에서 식 `2+3*t^2`를 얻는다. 그래프 1,201개 표본이 기대값과 일치했다. `.wun` 저장 후 새 세션에서 원문을 순서대로 재평가해 같은 표본을 얻었다. [세션 회귀](../ui/test_session.py) | 정의의 반환값과 이력은 10.3을 따른다. 그래프 자체는 스칼라로 재사용할 수 없다. [SetDelayed](https://reference.wolfram.com/language/ref/SetDelayed.html) · [D](https://reference.wolfram.com/language/ref/D.html) · [Plot](https://reference.wolfram.com/language/ref/Plot.html) |
| 정상·오류 경계 | `D[t^3,t]`의 기대값은 `3*t^2`, `D[t^3,{t,2}]`는 공식 고계 형식이며 WU-E100이다. 존재하지 않는 `Out[99]`는 WU-E102, `Sqrt[-1]`은 WU-E202, `Abs[-2]`는 WU-E205다. | 정의역·지원 형태 차이를 기록한다. 각 조건의 공식 메시지 태그 대응은 미확인이다. [Sqrt](https://reference.wolfram.com/language/ref/Sqrt.html) · [Abs](https://reference.wolfram.com/language/ref/Abs.html) · [MessageName](https://reference.wolfram.com/language/ref/MessageName.html) |
| 그래프 옵션 10개 | `Plot[x,{x,0,1},Axes->False,Grid->True,LineColor->"red",LineStyle->"dashed",LineWidth->2,PlotLegends->Automatic]`의 여섯 속성을 확인했다. `DensityPlot[x*y,{x,0,1},{y,0,1},ColorMap->"plasma",ColorBar->True]`는 색상표 표시, `ContourPlot[x+y,{x,0,1},{y,0,1},Levels->8]`은 8단계 요청이다. | WU의 자체 옵션 7개는 비교용 링크를 사용한다. [GridLines](https://reference.wolfram.com/language/ref/GridLines.html) · [ColorFunction](https://reference.wolfram.com/language/ref/ColorFunction.html) · [Contours](https://reference.wolfram.com/language/ref/Contours.html) |
| 선 스타일 | `Plot[x,{x,0,1},PlotStyle->Directive[Red,AbsoluteThickness[4]]]`는 빨강 4pt, 두께 5는 WU-E103이다. [스타일 회귀](../ui/test_advanced_commands.py) | 기본 팔레트의 색 이름과 실제 RGB는 구분한다. [AbsoluteThickness](https://reference.wolfram.com/language/ref/AbsoluteThickness.html)는 포인트, [Thickness](https://reference.wolfram.com/language/ref/Thickness.html)는 상대 폭이다. |
| 해 재사용 | `Solve[x^2==9,x,Reals]` → `%+1`은 실근 -3, 3을 표시한 뒤 WU-E102를 반환한다. | [Solve](https://reference.wolfram.com/language/ref/Solve.html)의 규칙 목록을 [ReplaceAll](https://reference.wolfram.com/language/ref/ReplaceAll.html)로 사용하는 흐름은 후속 후보로 둔다. |
