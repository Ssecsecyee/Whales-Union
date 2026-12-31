"""Offline reference entries for supported notebook input."""

from dataclasses import dataclass
from unicodedata import normalize


@dataclass(frozen=True)
class CommandHelp:
    name: str
    signature: str
    summary_en: str
    summary_ko: str
    example: str
    aliases: tuple[str, ...] = ()


_COMMANDS = (
    CommandHelp("Expand", "Expand[expr]",
                "Expand a polynomial and combine like terms.",
                "다항식을 전개하고 동류항을 정리합니다.",
                "Expand[(x+1)^2]", ("expand polynomial", "다항식 전개")),
    CommandHelp("Factor", "Factor[expr] / Factor[expr,x]",
                "Factor a univariate polynomial of degree at most two over the rationals. The default variable is x.",
                "유리수 계수의 단변수 2차 이하 다항식을 인수분해합니다. 기본 변수는 x입니다.",
                "Factor[x^2-1]", ("factorization", "인수분해")),
    CommandHelp("Solve", "Solve[lhs==rhs,x] / Solve[lhs==rhs,x,Reals]",
                "Return rules for a univariate real equation of degree at most two. Save with s=Solve[...] or use Out[n][[i]] in a later cell. A single = also works.",
                "한 변수의 2차 이하 방정식에서 실근을 치환 규칙으로 돌려줍니다. s=Solve[...]로 저장하거나 다음 셀에서 Out[n][[i]]로 꺼낼 수 있습니다. 등호 하나(=)도 허용합니다.",
                "Solve[x^2==1,x,Reals]", ("equation", "quadratic", "방정식", "이차방정식", "실근")),
    CommandHelp("Part", "Part[expr,i,…] / expr[[i,…]]",
                "Select an item in Solve results or rules. Use a nonzero integer; negatives count from the end.",
                "Solve의 해집합이나 규칙에서 항목을 꺼냅니다. 0이 아닌 정수를 쓰며 음수는 끝에서부터 셉니다.",
                "Part[Solve[x^2==1,x,Reals],1,1,2]", ("solution extraction", "해 추출")),
    CommandHelp("ReplaceAll", "ReplaceAll[expr,rules] / expr /. rules",
                "Substitute Solve rules or explicit symbol-to-value rules into a supported scalar expression or equality.",
                "지원하는 스칼라 식이나 등식에 Solve 결과 또는 변수->값 규칙을 대입합니다.",
                "ReplaceAll[x^2==1,{x->-1}]", ("substitution", "verify solution", "치환", "검산")),
    CommandHelp("D", "D[expr,x] / D[expr,{x,n}]",
                "Differentiate with respect to one real variable. Use an integer order from 0 to 12.",
                "지정한 실수 변수로 미분합니다. 0~12차 정수 차수를 지원합니다.",
                "D[Sin[x],x]", ("differentiate", "derivative", "미분", "도함수")),
    CommandHelp("Integrate", "Integrate[expr,x] / Integrate[expr,{x,a,b}]",
                "Find an antiderivative or compute a supported definite integral on a finite interval.",
                "원시함수를 구하거나 유한 구간에서 지원하는 정적분을 계산합니다.",
                "Integrate[Sin[x],{x,0,Pi}]", ("integral", "antiderivative", "적분", "정적분", "부정적분")),
    CommandHelp("Plot", "Plot[expr,{x,a,b},…] / Plot[{f,g,…},{x,a,b},…]",
                "Plot up to eight real curves on shared axes. Use PlotLegends->None to hide labels or Automatic to add them. "
                "PlotStyle->Blue sets the shared line color. LineColor and LineWidth remain available.",
                "한 좌표축에 실수 곡선을 최대 8개 그립니다. PlotLegends는 None으로 숨기고 Automatic으로 표시합니다. "
                "PlotStyle->Blue는 공통 선 색을 지정합니다. LineColor와 LineWidth도 지원합니다.",
                "Plot[{Sin[x],Cos[x]},{x,0,Pi},PlotLegends->Automatic]",
                ("line plot", "2D graph", "그래프", "복수 곡선", "범례")),
    CommandHelp("Plot3D", "Plot3D[expr,{x,a,b},{y,c,d},…]",
                "Draw a surface or a list of up to six surfaces over two finite ranges.",
                "두 유한 범위에서 곡면 하나 또는 최대 6개의 곡면 목록을 그립니다.",
                "Plot3D[Sin[x]*Cos[y],{x,-3,3},{y,-3,3}]", ("surface", "3D graph", "곡면", "3차원 그래프")),
    CommandHelp("ParametricPlot", "ParametricPlot[{fx,fy},{t,a,b},…]",
                "Draw a plane curve. PlotStyle accepts Blue, Orange, Green, Red, Purple or Gray.",
                "평면 매개변수 곡선을 그립니다. PlotStyle에는 Blue, Orange, Green, Red, Purple, Gray를 지정할 수 있습니다.",
                "ParametricPlot[{Cos[t],Sin[t]},{t,0,2*Pi},PlotStyle->Blue]", ("parametric curve", "매개변수 곡선", "원")),
    CommandHelp("ParametricPlot3D", "ParametricPlot3D[{fx,fy,fz},{t,a,b},…]",
                "Draw one coordinate triple or a list of up to six curves. Directive sets color and AbsoluteThickness (0.5–4 points).",
                "좌표 세 개 또는 최대 6개의 공간 곡선 목록을 그립니다. Directive로 색상과 선 두께(AbsoluteThickness, 0.5~4포인트)를 지정합니다.",
                "ParametricPlot3D[{Cos[t],Sin[t],t/(2*Pi)},{t,0,10*Pi},PlotStyle->Directive[Blue,AbsoluteThickness[3]]]",
                ("parametric curve", "helix", "매개변수 곡선", "나선")),
    CommandHelp("DensityPlot", "DensityPlot[expr,{x,a,b},{y,c,d},…]",
                "Show the values of a scalar field as colors on a plane.",
                "평면에서 스칼라 함수의 값을 색으로 표시합니다.",
                'DensityPlot[x*y,{x,-1,1},{y,-1,1},ColorMap->"plasma",ColorBar->True]',
                ("density", "heatmap", "밀도 그래프", "히트맵", "색상표")),
    CommandHelp("ContourPlot", "ContourPlot[expr,{x,a,b},{y,c,d},…]",
                "Draw level curves of a scalar field. Use Levels to set the contour count.",
                "스칼라 함수의 등고선을 그립니다. Levels로 등고선 수를 지정합니다.",
                "ContourPlot[x^2+y^2,{x,-2,2},{y,-2,2},Levels->8]", ("contour", "level curve", "등고선", "등위선")),
    CommandHelp("GraphicsRow", "GraphicsRow[{g1,g2,…}] / {g1,g2,…}",
                "Display two to six graph commands side by side in one output.",
                "그래프 명령 2~6개의 결과를 한 출력에 나란히 표시합니다.",
                "GraphicsRow[{Plot[Sin[x],{x,0,Pi}],DensityPlot[x*y,{x,-1,1},{y,-1,1}]}]",
                ("graph group", "plot row", "그래프 묶음", "그래프 나란히")),
    CommandHelp("Show", "Show[g1,g2,…] / Show[{g1,g2,…},PlotRange->All]",
                "Overlay graph commands of the same dimension on one set of axes.",
                "같은 차원의 그래프 명령을 한 좌표축에 겹쳐 표시합니다.",
                "Show[Plot[Sin[x],{x,0,Pi}],Plot[Cos[x],{x,0,Pi},PlotStyle->Red],PlotRange->All]",
                ("overlay", "combine graphs", "그래프 합성", "그래프 겹치기")),
    CommandHelp("Sin", "Sin[expr]", "Compute the sine of an angle in radians.",
                "라디안 각도의 사인을 구합니다.", "Sin[Pi/2]", ("sine", "사인", "삼각함수")),
    CommandHelp("Cos", "Cos[expr]", "Compute the cosine of an angle in radians.",
                "라디안 각도의 코사인을 구합니다.", "Cos[Pi]", ("cosine", "코사인", "삼각함수")),
    CommandHelp("Tan", "Tan[expr]", "Compute the tangent of an angle in radians where defined.",
                "정의역 안에서 라디안 각도의 탄젠트를 구합니다.", "Tan[Pi/4]", ("tangent", "탄젠트", "삼각함수")),
    CommandHelp("Sqrt", "Sqrt[expr]", "Compute the nonnegative square root on the real domain.",
                "실수 범위에서 음이 아닌 제곱근을 구합니다.", "Sqrt[9]", ("square root", "제곱근", "근호")),
    CommandHelp("Exp", "Exp[expr]", "Compute the natural exponential.",
                "자연지수 함수의 값을 구합니다.", "Exp[0]", ("exponential", "자연지수", "지수함수")),
    CommandHelp("Log", "Log[expr]", "Compute the natural logarithm of a positive input.",
                "양수의 자연로그를 구합니다.", "Log[E]", ("ln", "natural logarithm", "자연로그", "로그")),
    CommandHelp("Abs", "Abs[expr]",
                "Use absolute value in graphs. In symbolic calculations, use it inside Log.",
                "그래프에서 절댓값을 사용할 수 있습니다. 기호 계산에서는 Log 안에서 사용합니다.",
                "Plot[Abs[x],{x,-1,1}]", ("absolute value", "절댓값", "절대값")),
    CommandHelp("ArcSin", "ArcSin[expr]", "Compute the principal real inverse sine in radians.",
                "실수 범위에서 역사인의 주값을 라디안으로 구합니다.", "ArcSin[0]", ("asin", "inverse sine", "역사인", "아크사인")),
    CommandHelp("ArcCos", "ArcCos[expr]", "Compute the principal real inverse cosine in radians.",
                "실수 범위에서 역코사인의 주값을 라디안으로 구합니다.", "ArcCos[1]", ("acos", "inverse cosine", "역코사인", "아크코사인")),
    CommandHelp("ArcTan", "ArcTan[expr]", "Compute the principal real inverse tangent in radians.",
                "실수 범위에서 역탄젠트의 주값을 라디안으로 구합니다.", "ArcTan[0]", ("atan", "inverse tangent", "역탄젠트", "아크탄젠트")),
    CommandHelp("Assignment", "name = expr",
                "Evaluate an expression and bind its value to a variable in this notebook session.",
                "수식을 평가해 현재 노트북 세션의 변수에 값을 저장합니다.",
                "a=5", ("set", "variable definition", "변수", "변수 정의", "대입")),
    CommandHelp("Function definition", "f[x_]:=expr / f(x)=expr",
                "Define a function for this notebook session. Its body is resolved when called.",
                "현재 노트북 세션에 함수를 정의합니다. 함수 본문은 호출할 때 해석합니다.",
                "f[x_]:=x^2+1", ("delayed definition", "user function", "함수 정의", "사용자 정의 함수", "지연 정의")),
    CommandHelp("%", "%",
                "Use the immediately preceding evaluation (Out[-1]). A graph or error cannot be used as a scalar. Run 2+3 first.",
                "바로 직전 실행 결과(Out[-1])를 참조합니다. 그래프나 오류를 건너뛰지 않습니다. 예제 직전에 2+3을 실행하세요.",
                "%^2", ("previous result", "previous output", "이전 결과", "직전 출력")),
    CommandHelp("Out", "Out[n]",
                "Use a scalar by execution number, or count back with Out[-n]. In a fresh notebook run 2+3 first.",
                "실행 번호로 스칼라를 참조합니다. Out[-n]은 직전부터 n번째 실행입니다. 새 노트북에서 먼저 2+3을 실행하세요.",
                "Out[1]^2", ("output history", "execution number", "이전 결과", "실행 번호", "결과 참조")),
)


def _search_text(value: str) -> str:
    return " ".join(normalize("NFC", value).casefold().split())


def search_commands(query: str) -> tuple[CommandHelp, ...]:
    """Find entries by name, signature, description or alias in either language."""
    query = _search_text(query)
    if not query:
        return _COMMANDS
    terms = query.split()
    ranked = []
    for entry in _COMMANDS:
        names = tuple(map(_search_text, (entry.name, *entry.aliases)))
        fields = (*names, *map(_search_text, (entry.signature, entry.summary_en, entry.summary_ko)))
        if not all(any(term in field for field in fields) for term in terms):
            continue
        if query == names[0]:
            rank = 0
        elif query in names[1:]:
            rank = 1
        elif names[0].startswith(query):
            rank = 2
        else:
            rank = 3
        ranked.append((rank, entry))
    return tuple(entry for _, entry in sorted(ranked, key=lambda match: match[0]))
