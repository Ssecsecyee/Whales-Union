"""Stable notebook diagnostic identifiers over the existing output status contract."""

from locale_ui import diagnostic, tr


def cell_diagnostic(status: str, source: str) -> tuple[str, str]:
    """Keep native status and detail intact for saved documents and support reports."""
    if status == "INTERNAL_ERROR":
        return "WU-E300", tr("내부 오류가 발생했습니다. 진단을 복사하고 셀을 다시 실행하세요.")
    if status == "INVALID_REQUEST":
        if (source.startswith(("Out[", "Part 위치", "이전 결과 참조", "해당 실행 번호", "실패한 실행의 결과"))
                or "스칼라 수식으로 참조" in source or "이전 수식 결과" in source):
            return "WU-E102", diagnostic(source, "이전 출력을 수식으로 참조할 수 없습니다. 실행 번호와 결과 종류를 확인하세요.")
        if source.startswith(("PlotStyle에는", "선 두께는", "Solve는 실수 범위", "미분 차수는")):
            return "WU-E103", diagnostic(source, "입력을 확인하세요.")
        if source == "PlotLegends 옵션의 값 형식을 확인하세요.":
            return "WU-E103", tr("PlotLegends에는 None 또는 Automatic을 사용하세요.")
        if source == "그래프 범위에는 실수 상수식을 입력하세요.":
            return "WU-E104", tr(source)
        if "그래프 옵션" in source or "이 그래프에 사용할 수 없는 옵션" in source:
            return "WU-E103", tr("선택한 명령에서 지원하는 옵션과 값을 F1 도움말에서 확인하세요.")
        if "괄호" in source:
            return "WU-E101", tr("괄호 짝과 마지막 연산자 뒤의 수식을 확인하세요.")
        return "WU-E100", diagnostic(source, "입력을 확인하세요.") if source else tr("입력을 확인하세요.")
    if status == "ENGINE_ERROR":
        if source == "Division by zero":
            return "WU-E201", tr("분모가 0입니다. 분모의 값이나 변수 정의를 확인하세요.")
        if source == "syntax error":
            return "WU-E101", tr("괄호 짝과 마지막 연산자 뒤의 수식을 확인하세요.")
        if source.startswith("Invalid real domain:"):
            return "WU-E202", tr("실수 정의역을 벗어났습니다. 근호·로그의 인수와 변수 범위를 확인하세요.")
        if source.startswith("Cannot prove continuity on the closed interval:"):
            return "WU-E203", tr("적분 구간 전체의 연속성을 확인할 수 없습니다. 특이점과 양 끝값을 확인하세요.")
        if source == "Polynomial degree greater than two is unsupported":
            return "WU-E204", tr("현재 2차 이하 다항식만 지원합니다. 식의 차수를 확인하세요.")
        if source == "abs is supported only as the argument of log":
            return "WU-E205", tr("Abs는 현재 그래프 또는 Log 안에서만 지원합니다. 예: Plot[Abs[x],{x,-1,1}]")
        if source.startswith("Unsupported "):
            return "WU-E205", tr("이 연산은 현재 지원 범위를 벗어납니다. F1에서 인수와 지원 조건을 확인하세요.")
        return "WU-E200", diagnostic(source, "계산할 수 없습니다.") if source else tr("계산할 수 없습니다.")
    return "WU-E900", diagnostic(source, "계산할 수 없습니다.") if source else tr("계산할 수 없습니다.")
