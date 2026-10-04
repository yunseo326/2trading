from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "reports" / "rmse2-similar-strategy-deep-research.docx"

SOURCES = [
    ("내부 백테스트 자료", "S8 concentration versus Best5와 trade expectancy", "2026-09-09", None,
     "2016-01-01부터 2026-08-31까지 S8 S3 RMSE2의 비용 반영 성과와 연도 제거 스트레스"),
    ("Avellaneda and Lee", "Statistical Arbitrage in the US Equities Market", "2010",
     "https://math.nyu.edu/~avellane/AvellanedaLeeStatArb071108.pdf",
     "PCA 및 섹터 ETF 잔차 평균회귀 60일 추정창 진입과 청산 임계값 거래비용 및 거래량 정보"),
    ("Da Liu and Schaumburg", "Decomposing Short Term Return Reversal", "2011",
     "https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr513.pdf",
     "업종과 현금흐름 효과를 제거한 잔차 반전과 유동성 충격"),
    ("Gatev Goetzmann and Rouwenhorst", "Pairs Trading Performance of a Relative Value Arbitrage Rule", "1999 and 2006",
     "https://www.nber.org/papers/w7032",
     "정규화 가격 거리 기반 페어 트레이딩과 연환산 초과수익"),
    ("Do and Faff", "Are Pairs Trading Profits Robust to Trading Costs", "2012",
     "https://onlinelibrary.wiley.com/doi/10.1111/j.1475-6803.2012.01317.x",
     "수수료 시장충격 공매도 비용 반영 후 페어 성과와 2002년 이후 약화"),
    ("Engle and Granger", "Co Integration and Error Correction Representation Estimation and Testing", "1987",
     "https://ideas.repec.org/a/ecm/emetrp/v55y1987i2p251-76.html",
     "비정상 시계열 사이의 공적분과 오차수정 표현"),
    ("Lo Mamaysky and Wang", "Foundations of Technical Analysis", "2000",
     "https://business.columbia.edu/sites/default/files-efs/pubfiles/19268/Lo-Mamaysky_wang_foundations.pdf",
     "주관적 차트 패턴의 자동 인식과 조건부 수익분포"),
    ("Osler", "Support for Resistance Technical Analysis and Intraday Exchange Rates", "2000",
     "https://www.newyorkfed.org/medialibrary/media/research/epr/2000/EPRvol6No2.pdf",
     "실제 발표된 지지 저항선과 장중 추세 중단 예측"),
    ("Brock Lakonishok and LeBaron", "Simple Technical Trading Rules and the Stochastic Properties of Stock Returns", "1992",
     "https://technicalanalysis.org.uk/support-and-resistance/BrockLakonishokLeBaron1992.pdf",
     "이동평균과 거래범위 돌파 규칙의 장기 표본 검정"),
    ("Marshall Cahan and Cahan", "Does Intraday Technical Analysis in the US Equity Market Have Value", "2008",
     "https://www.sciencedirect.com/science/article/pii/S0927539807000588",
     "7846개 장중 기술 규칙의 데이터 스누핑 조정 후 비유효성"),
    ("Fang Jacobsen and Qin", "Popularity versus Profitability Evidence from Bollinger Bands", "2014",
     "https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2484322",
     "볼린저 밴드 예측력의 시장별 소멸과 공표 후 약화"),
    ("Bajgrowicz and Scaillet", "Technical Trading Revisited False Discoveries Persistence Tests and Transaction Costs", "2012",
     "https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1095202",
     "거짓발견률 지속성 검정 거래비용 반영 후 기술 규칙 성과 약화"),
    ("White", "A Reality Check for Data Snooping", "2000",
     "https://onlinelibrary.wiley.com/doi/10.1111/1468-0262.00152",
     "다중 전략 탐색에서 최선 모델이 우연인지 검정하는 현실성 검정"),
    ("Bailey Borwein Lopez de Prado and Zhu", "The Probability of Backtest Overfitting", "2015",
     "https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf",
     "조합적 대칭 교차검증과 백테스트 과적합 확률"),
    ("McLean and Pontiff", "Does Academic Research Destroy Stock Return Predictability", "2016",
     "https://onlinelibrary.wiley.com/doi/abs/10.1111/jofi.12365",
     "97개 예측변수의 표본 외 26퍼센트 및 공표 후 58퍼센트 수익 감소"),
    ("Harvey Liu and Zhu", "And the Cross Section of Expected Returns", "2016",
     "https://www.nber.org/papers/w20592",
     "다중검정 환경에서 신규 팩터에 더 높은 통계적 문턱 필요"),
    ("Moreira and Muir", "Volatility Managed Portfolios", "2017",
     "https://www.nber.org/papers/w22208",
     "고변동 시 위험을 줄이는 변동성 관리가 여러 팩터의 샤프를 개선"),
    ("Sullivan Timmermann and White", "Data Snooping Technical Trading Rule Performance and the Bootstrap", "1999",
     "https://onlinelibrary.wiley.com/doi/10.1111/0022-1082.00163",
     "기술 규칙 전체 탐색공간을 고려한 데이터 스누핑 조정"),
    ("US Securities and Exchange Commission", "Investment Adviser Marketing Past Proposals are Not Necessarily Indicative of Future Adoptions", "2020",
     "https://www.sec.gov/newsroom/speeches-statements/lee-crenshaw-marketing-2020-12-22",
     "가상 성과의 기준 가정 위험과 한계를 이해할 수 있도록 제시할 필요"),
]


def shade(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=90, start=110, bottom=90, end=110):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_cell_border(cell, color="D9D9D9", size="6"):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        el = borders.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            borders.append(el)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), size)
        el.set(qn("w:color"), color)


def set_font(run, name="Malgun Gothic", size=None, bold=None, color="000000"):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)


def add_hyperlink(paragraph, text, url):
    part = paragraph.part
    rid = part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), rid)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "1F4E79")
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    rpr.append(color)
    rpr.append(underline)
    rfonts = OxmlElement("w:rFonts")
    rfonts.set(qn("w:ascii"), "Malgun Gothic")
    rfonts.set(qn("w:hAnsi"), "Malgun Gothic")
    rfonts.set(qn("w:eastAsia"), "Malgun Gothic")
    rpr.append(rfonts)
    run.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    run.append(t)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def add_ref(paragraph, n):
    run = paragraph.add_run(f"[{n}]")
    set_font(run, size=8, color="1F4E79")
    run.font.superscript = True


def add_para(doc, text="", refs=(), bold_lead=None, space_after=6):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.22
    if bold_lead and text.startswith(bold_lead):
        r = p.add_run(bold_lead)
        set_font(r, size=10.2, bold=True)
        text = text[len(bold_lead):]
    r = p.add_run(text)
    set_font(r, size=10.2)
    for ref in refs:
        add_ref(p, ref)
    return p


def add_bullets(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.18
        r = p.add_run(item)
        set_font(r, size=9.8)


def add_numbered(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Number")
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.18
        r = p.add_run(item)
        set_font(r, size=9.8)


def add_heading(doc, text, level=1):
    p = doc.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(5)
    r = p.add_run(text)
    set_font(r, size=15 if level == 1 else 11.5, bold=True)
    return p


def add_table(doc, headers, rows, widths=None, font_size=8.3):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    for j, h in enumerate(headers):
        hdr[j].text = h
        shade(hdr[j], "243447")
        hdr[j].vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_margins(hdr[j])
        set_cell_border(hdr[j])
        for p in hdr[j].paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for r in p.runs:
                set_font(r, size=font_size, bold=True, color="FFFFFF")
        if widths:
            hdr[j].width = Cm(widths[j])
    tr_pr = table.rows[0]._tr.get_or_add_trPr()
    rep = OxmlElement("w:tblHeader")
    rep.set(qn("w:val"), "true")
    tr_pr.append(rep)
    for i, row in enumerate(rows):
        cells = table.add_row().cells
        for j, value in enumerate(row):
            cells[j].text = str(value)
            cells[j].vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cells[j])
            set_cell_border(cells[j])
            if i % 2:
                shade(cells[j], "F3F6F8")
            if widths:
                cells[j].width = Cm(widths[j])
            for p in cells[j].paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j in (0, len(row)-1) else WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.05
                for r in p.runs:
                    set_font(r, size=font_size)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)
    return table


def page_break(doc):
    doc.add_page_break()


def build():
    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(1.8)
    sec.left_margin = Cm(2.0)
    sec.right_margin = Cm(2.0)

    normal = doc.styles["Normal"]
    normal.font.name = "Malgun Gothic"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Malgun Gothic")
    normal.font.size = Pt(10.2)
    for sname in ("Title", "Heading 1", "Heading 2"):
        style = doc.styles[sname]
        style.font.name = "Malgun Gothic"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Malgun Gothic")
        style.font.color.rgb = RGBColor(0, 0, 0)

    title = doc.add_paragraph(style="Title")
    title.paragraph_format.space_after = Pt(18)
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = title.add_run("RMSE2 유사 전략 연구와 연 40퍼센트 초과 목표 검증 설계")
    set_font(r, size=24, bold=True)

    add_para(doc,
             "이 문서는 미국 주식 일봉과 현재 RMSE2 운용 구조를 전제로 평균회귀 추세선 지지저항 스프레드 전략을 비교하고 실제 연구 우선순위를 제안한다. 핵심 결론은 단순 채널 배수를 더 많이 탐색하는 것보다 시장과 업종의 공통 움직임을 제거한 잔차를 거래하고 가격 구조를 독립 확인값으로 쓰는 편이 타당하다는 것이다. 연 40퍼센트 초과는 약속할 수 있는 결과가 아니라 엄격한 순수 표본 외 검증을 통과해야 하는 포트폴리오 목표다.")

    add_heading(doc, "핵심 결론", 1)
    add_bullets(doc, [
        "가장 높은 우선순위는 섹터 ETF 또는 PCA로 설명되는 공통 수익을 제거한 뒤 남은 잔차에 RMSE 채널을 적용하는 방식이다. 이는 RMSE2의 강점을 유지하면서 시장 전체 하락과 종목 고유 과매도를 구분한다.",
        "두 번째는 업종 내 잔차 반전이다. 단순 낙폭보다 비기초적 가격 충격을 분리한 반전이 더 강했다는 원 연구가 있어 현재 하단 이탈 후보의 랭킹 개선에 적합하다.",
        "저점 연결 추세선과 수평 지지선은 독립 전략보다는 합류 확인값으로 연구해야 한다. 차트 패턴이 조건부 정보를 가질 수 있다는 근거는 있으나 규칙 선택과 비용을 엄격히 조정한 연구에서는 단순 기술 규칙의 지속성이 약했다.",
        "페어와 공적분 스프레드는 수익률 엔진보다 상관이 낮은 분산 엔진에 가깝다. 비용 반영 성과가 낮아졌고 2002년 이후 단순 페어의 수익성이 크게 약해졌다는 결과를 고려해야 한다.",
        "40퍼센트 초과 목표는 후보 전략 하나의 최고 CAGR이 아니라 RMSE2 S8 S3와 상관이 낮은 여러 소매 전략의 공동자본 포트폴리오에서 검정해야 한다. 레버리지로 수익률 숫자만 키우는 것은 목표 달성이 아니다.",
    ])

    add_heading(doc, "현재 기준선", 1)
    add_para(doc,
             "내부 비용 반영 일별 MTM 자료에서 2016년부터 2026년 8월까지 RMSE2는 CAGR 29.35퍼센트 MDD 마이너스 38.96퍼센트 Calmar 0.75였다. 현재 포트폴리오에서 수락된 929건의 거래는 평균 순수익 1.37퍼센트 중앙값 1.69퍼센트 승률 74.38퍼센트였다. 같은 기준의 S8은 CAGR 39.84퍼센트였지만 MDD 마이너스 48.41퍼센트와 중앙값 마이너스 4.93퍼센트를 기록했다.", refs=(1,))
    add_table(doc,
              ["전략", "CAGR", "MDD", "Calmar", "거래당 평균", "중앙값", "승률"],
              [
                  ["S8", "39.84%", "-48.41%", "0.82", "6.38%", "-4.93%", "46.23%"],
                  ["S3", "30.03%", "-38.77%", "0.77", "6.29%", "2.18%", "51.95%"],
                  ["RMSE2", "29.35%", "-38.96%", "0.75", "1.37%", "1.69%", "74.38%"],
              ], widths=[2.3, 2.0, 2.0, 1.8, 2.5, 2.2, 2.0], font_size=8.5)
    add_para(doc,
             "S8의 최고 수익 연도 2020년 2023년 2025년을 모든 전략에서 공통 제거하면 CAGR은 RMSE2 24.69퍼센트 S3 22.51퍼센트 S8 20.23퍼센트가 된다. 이 결과는 RMSE2가 S8의 대형 승자 연도와 다른 시기에 강했다는 뜻이며 새로운 연구의 목적은 RMSE2의 승률을 더 높이는 것이 아니라 기대수익과 자본 회전율을 높이면서 이 분산 특성을 보존하는 데 있다.", refs=(1,))

    page_break(doc)
    add_heading(doc, "전략 지형", 1)
    add_para(doc,
             "평균회귀 전략은 무엇을 평균으로 정의하느냐에 따라 완전히 다른 위험을 가진다. 가격 자체의 이동평균을 평균으로 삼는 전략은 시장 방향에 노출된다. 섹터나 시장으로 설명되지 않는 잔차를 평균으로 삼는 전략은 상대가치에 가깝다. 지지선과 추세선은 평균이라기보다 거래자가 기억하는 가격 구역을 정의하며 스프레드는 두 자산 또는 한 종목과 팩터 복제 포트폴리오 사이의 상대 가격을 정의한다.")
    add_table(doc,
              ["전략군", "평균 또는 기준선", "진입 논리", "주요 위험", "RMSE2 역할"],
              [
                  ["가격 채널", "회귀선 이동평균 중앙값", "하단 편차가 임계값 초과", "추세 붕괴를 과매도로 오인", "직접 대체"],
                  ["잔차 평균회귀", "시장 업종 팩터 제거 잔차", "고유 잔차의 음의 z 점수", "팩터 구조 변화", "최우선 확장"],
                  ["교차단면 반전", "같은 업종 종목의 상대 순위", "동종 대비 과도한 약세", "뉴스와 부도 위험", "후보 랭킹"],
                  ["저점 추세선", "확정 저점의 상승 지지선", "선 근처 과매도 후 반등", "피벗 확정 지연과 주관성", "합류 필터"],
                  ["수평 지지선", "반복 저점 가격 군집", "지지 구역 재진입 또는 반등", "선택 편향과 돌파 위험", "합류 필터"],
                  ["페어 스프레드", "두 유사 종목의 상대 가격", "스프레드 확대 후 수렴", "공적분 붕괴와 공매도", "분산 소매"],
                  ["PCA 바스켓", "다수 팩터 복제 포트폴리오", "잔차 OU 평균회귀", "추정 불안정과 회전율", "기관형 확장"],
                  ["변동성 밴드", "표준편차 ATR 분위수", "극단 밴드 밖에서 역방향", "널리 알려진 규칙의 약화", "대조군"],
              ], widths=[2.2, 3.2, 3.5, 3.3, 2.6], font_size=7.6)

    add_heading(doc, "잔차 기반 평균회귀", 1)
    add_para(doc,
             "Avellaneda와 Lee는 종목 수익을 PCA 팩터 또는 섹터 ETF로 설명한 뒤 남은 고유 수익을 평균회귀 과정으로 모델링했다. 연구는 60일 추정창과 잔차 1.25 표준편차 진입 0.5 표준편차 청산을 고정했고 편도 5bp 비용을 반영했다. 거래량이 낮은 날의 역행 신호를 더 신뢰하는 거래시간 변환도 다수 전략을 개선했다.", refs=(2,))
    add_para(doc,
             "현재 RMSE2에 가장 자연스럽게 결합하는 구현은 로그 가격 자체가 아니라 섹터 중립 잔차에 RANSAC 회귀 채널을 적용하는 것이다. 종목 로그수익을 SPY와 섹터 ETF 수익에 롤링 회귀하고 누적 잔차를 만든 뒤 RMSE 또는 잔차 표준편차로 정규화한다. 이렇게 하면 시장 전체가 하락해 모든 종목이 채널 아래로 내려오는 날과 특정 종목만 이례적으로 밀리는 날을 구분할 수 있다.")
    add_para(doc,
             "Da Liu Schaumburg의 분해는 단순 최근 손실보다 업종 공통요인과 현금흐름 뉴스를 제거한 잔차 반전이 핵심임을 보여준다. 1982년부터 2009년 표본에서 잔차 반전의 위험조정 성과가 표준 반전보다 세 배였고 결론부에서는 월 1.34퍼센트의 3팩터 알파를 보고했다. 이는 현재 RMSE2 후보를 이탈폭만으로 정렬하기보다 업종 대비 잔차 충격으로 정렬할 근거가 된다.", refs=(3,))

    add_heading(doc, "잔차 전략의 구현 후보", 2)
    add_numbered(doc, [
        "섹터 잔차 RMSE2는 60일과 120일 롤링 회귀로 종목 수익을 SPY와 섹터 ETF에 적합한다. 누적 잔차가 하단 1.5배 2.0배 2.5배를 이탈하고 OU 반감기가 3일에서 30일 사이일 때만 진입한다.",
        "업종 교차단면 반전은 최근 5일 또는 20일 종목 수익에서 업종 중앙값을 빼고 하위 분위 종목을 매수한다. 수익 발표와 영구적 악재를 구분하기 위해 갭과 거래량 급증을 별도 상태로 둔다.",
        "PCA 잔차 RMSE2는 대형 유동 종목의 상위 고유벡터로 공통 움직임을 제거한다. PCA 차원은 고정 후보 3개 5개 10개만 시험하고 매 폴드의 훈련 구간에서 하나를 고른다.",
        "동적 베타 잔차는 고정 OLS 대신 지수 가중 회귀 또는 칼만 필터로 베타 변화를 추적한다. 복잡성이 커지므로 고정 회귀를 이긴 경우에만 유지한다.",
    ])

    page_break(doc)
    add_heading(doc, "저점과 저점을 잇는 추세선", 1)
    add_para(doc,
             "저점 추세선은 최소 두 개의 확정된 스윙 저점을 잇는 상승 지지선이다. 실전에서 가장 큰 오류는 오늘 시점에 아직 확인되지 않은 미래 저점을 과거 차트에 소급해 사용하는 것이다. 피벗 저점이 좌우 각각 k개 봉보다 낮다는 정의를 쓰면 신호는 오른쪽 k개 봉이 지난 뒤에만 사용할 수 있다.")
    add_para(doc,
             "차트 패턴을 계산 가능한 규칙으로 바꾸는 방향은 타당하다. Lo Mamaysky Wang은 비모수 커널 회귀로 주관적 패턴을 자동화하고 일부 패턴이 조건부 수익분포에 추가 정보를 준다고 보고했다. 다만 이는 곧바로 거래비용 후 초과수익을 보장하지 않으며 패턴 탐지와 포트폴리오 실행을 분리해 검증해야 한다.", refs=(7,))
    add_table(doc,
              ["방법", "정의", "장점", "치명적 오류", "시험 용도"],
              [
                  ["최근 두 피벗선", "최근 확정 저점 두 개 연결", "단순하고 설명 가능", "두 점이면 언제나 선이 생김", "기준선"],
                  ["다중 접촉선", "세 개 이상 저점의 오차 최소화", "우연한 선 감소", "접촉 허용폭 선택", "우선 후보"],
                  ["하위 분위 회귀선", "로그가격 10 또는 20분위 회귀", "모든 관측치 사용", "강한 하락에서 지연", "우선 후보"],
                  ["Theil Sen 하단선", "강건 기울기와 하단 절편", "이상치 저항", "계산량과 정의 다양성", "보조 후보"],
                  ["RANSAC 저점선", "저점 후보의 강건 직선 적합", "현 엔진과 재사용 가능", "seed와 inlier 임계값", "우선 후보"],
              ], widths=[2.5, 3.8, 3.1, 3.3, 2.3], font_size=7.7)
    add_para(doc,
             "추천 규칙은 상승 기울기 접촉 세 번 이상 최근 120봉 위반률 10퍼센트 이하라는 구조 조건을 먼저 고정하고 가격이 선에서 0에서 0.75 ATR 위에 있으며 동시에 RMSE2 하단 이탈 후 재진입할 때 매수하는 것이다. 추세선 단독 매수가 아니라 통계적 과매도와 구조적 지지가 같은 방향을 가리키는지를 보는 합류 규칙이다.")
    add_para(doc,
             "추세선은 기울기가 있기 때문에 가격수준의 단위와 분할 조정 방식에 민감하다. 로그 조정가격으로 선을 적합하고 실제 체결가격은 당시 원가격에 매핑해야 한다. 피벗 확정 지연 거래일 다음날 시가 체결 corporate action과 상장폐지 티커를 예외로 남기는 규칙도 기존 프로젝트 원칙과 일치시켜야 한다.")

    add_heading(doc, "수평 지지와 저항", 1)
    add_para(doc,
             "수평선은 동일 가격대에서 반복된 스윙 저점이나 고점이 수요와 공급을 집중시킨다는 가설이다. Osler는 실제 금융회사들이 발표한 장중 외환 지지저항선이 무작위 선보다 추세 중단을 잘 예측했고 효과가 수일 지속되었다고 보고했다. 그러나 시장과 시간대가 외환 장중 자료이므로 미국 주식 일봉에 그대로 일반화할 수 없다.", refs=(8,))
    add_para(doc,
             "주식 일봉에서는 고정 한 줄보다 ATR 폭을 가진 가격 구역으로 정의하는 편이 낫다. 최근 252봉의 확정 피벗 저점을 가격 대비 1 ATR 이내로 군집화하고 접촉 횟수 최근성 반등폭 거래량을 점수화한다. RMSE2 진입 후보가 가장 가까운 지지 구역을 장중 하향 돌파했으나 종가에 재진입하면 실패한 돌파형 반전으로 분리할 수 있다.")
    add_para(doc,
             "단순 기술 규칙의 증거는 혼재한다. Brock 등의 초기 장기 표본은 이동평균과 거래범위 돌파 신호에 통계적 지지를 제시했지만 이후 대규모 규칙 탐색과 거래비용을 반영한 연구는 미래 우승 규칙을 사전에 고르기 어렵고 낮은 비용만으로도 이익이 사라질 수 있음을 보여준다.", refs=(9, 12, 18))

    page_break(doc)
    add_heading(doc, "스프레드와 페어", 1)
    add_para(doc,
             "스프레드는 두 가격의 단순 차이가 아니라 경제적으로 함께 움직일 근거가 있는 자산 사이의 상대 가치다. 가장 단순한 거리 방식은 형성기간의 정규화 가격경로가 가까운 두 종목을 짝지어 스프레드가 과거 표준편차를 크게 벗어나면 수렴에 베팅한다. Gatev 등의 연구는 자기금융 상위 페어 포트폴리오에서 연환산 초과수익 최대 약 12퍼센트를 보고했다.", refs=(4,))
    add_para(doc,
             "가격 차이 자체는 두 비정상 시계열의 허위 관계가 될 수 있다. 공적분 방식은 종목 A의 로그가격과 종목 B의 로그가격의 선형결합이 정상적인지 검사하고 잔차를 거래한다. Engle Granger의 오차수정 표현은 장기 균형과 단기 이탈을 분리하는 이론적 기반이지만 공적분 검정을 통과했다고 수렴이 미래에도 유지된다는 뜻은 아니다.", refs=(6,))
    add_para(doc,
             "현실적인 기대수익은 초기 논문보다 낮다. Do와 Faff는 수수료 시장충격 공매도 비용을 반영한 정교한 업종 내 페어에서 위험조정 수익 약 월 30bp를 보고했고 단순 페어와 단기 반전은 2002년 이후 대체로 수익성이 없었다. 따라서 페어는 40퍼센트 CAGR의 주 엔진이 아니라 시장 방향을 줄이는 분산 소매로 평가해야 한다.", refs=(5,))
    add_table(doc,
              ["스프레드 유형", "계산", "적합성 확인", "장점", "위험"],
              [
                  ["가격 비율", "log A minus log B", "평균과 분산 안정", "가장 단순", "헤지비율 고정"],
                  ["OLS 잔차", "log A minus beta log B", "ADF와 반감기", "규모 차이 반영", "회귀 방향 의존"],
                  ["공적분", "Engle Granger 또는 Johansen", "훈련구간 p값", "장기 관계 검정", "다중검정과 구조변화"],
                  ["섹터 ETF 잔차", "종목 minus beta ETF", "OU 속도와 분산비", "롱 전용 가능", "ETF가 기업 고유요인 미포착"],
                  ["PCA 바스켓", "종목 minus 팩터 복제", "잔차 정상성", "다수 공통요인 제거", "회전율과 해석 난도"],
                  ["교차단면 스프레드", "종목 수익 minus 업종 중앙값", "순위 지속성", "안정적이고 빠름", "절대시장 노출"],
              ], widths=[2.6, 3.3, 3.0, 3.0, 3.2], font_size=7.6)

    add_heading(doc, "밴드와 변동성 기반 대안", 1)
    add_para(doc,
             "실무에서 널리 쓰는 평균회귀 밴드는 이동평균 플러스 표준편차인 볼린저 밴드 이동평균 플러스 ATR인 켈트너 채널 롤링 중앙값 플러스 MAD 분위수 밴드와 회귀선 플러스 RMSE다. RMSE는 추세 적합 오차를 직접 측정하고 ATR은 실제 가격 범위를 측정하므로 같은 종목에서도 서로 다른 상태를 포착한다.")
    add_para(doc,
             "볼린저 밴드는 중요한 대조군이지만 성과 목표의 핵심 가설로 삼기 어렵다. 국제시장 연구는 미국에서 예측력이 먼저 사라지고 다른 시장에서도 뒤따라 약화된 결과를 제시한다. 이는 잘 알려진 규칙일수록 공표와 경쟁 뒤 성과가 약해질 수 있다는 일반적 증거와 일치한다.", refs=(11, 15))
    add_bullets(doc, [
        "RMSE와 ATR의 AND 조건은 신호 수를 크게 줄일 수 있으므로 RMSE 이탈 강도와 ATR 이탈 강도를 연속 점수로 합산하는 방식도 비교한다.",
        "표준편차 대신 MAD 또는 분위수 회귀를 사용하면 급락 하나가 밴드 자체를 넓혀 다음 신호를 무력화하는 문제를 줄일 수 있다.",
        "변동성이 높을수록 포지션 크기를 줄이는 변동성 관리는 여러 팩터의 샤프를 개선한 근거가 있다. 다만 현재 RMSE2의 20퍼센트 고정 슬롯과 별도 실험으로 비교해야 한다.",
    ])
    p = doc.paragraphs[-1]
    add_ref(p, 17)

    page_break(doc)
    add_heading(doc, "전략 후보 우선순위", 1)
    add_para(doc,
             "우선순위는 문헌의 직접성 현재 코드 재사용 가능성 S8과의 분산 가능성 룩어헤드 통제 난도 거래비용을 기준으로 정했다. 예상 CAGR은 제시하지 않는다. 공개 연구의 평균 성과를 현재 데이터에 이식해 40퍼센트를 주장하는 것은 근거가 없기 때문이다.")
    add_table(doc,
              ["순위", "후보", "연구 등급", "현재 RMSE2와 차이", "판정 기준"],
              [
                  ["1", "섹터 잔차 RMSE2", "A", "가격 대신 시장 업종 제거 잔차", "OOS CAGR 개선과 S8 상관 감소"],
                  ["2", "업종 잔차 반전 랭킹", "A", "이탈폭 대신 동종 대비 충격 순위", "기준선보다 슬롯 기대수익 증가"],
                  ["3", "RMSE2와 하위 분위 추세선 합류", "B", "상승 지지 구조 확인", "거래 감소를 상쇄할 평균수익"],
                  ["4", "RMSE2와 수평 피벗 군집 합류", "B", "반복 지지 구역과 재진입", "무작위 가격 구역 대비 우위"],
                  ["5", "PCA 잔차 바스켓", "B", "다중 팩터 제거", "비용 후 OOS와 차원 안정성"],
                  ["6", "업종 내 공적분 페어", "B", "롱숏 상대가치", "대차비용 후 독립 수익"],
                  ["7", "MAD 분위수 채널", "B", "RMSE 폭의 강건 대체", "극단기 충격 후 밴드 안정"],
                  ["8", "볼린저 켈트너 단순 반전", "C", "널리 알려진 밴드", "대조군으로만 사용"],
                  ["9", "피보나치 수평선", "C", "자의적 비율 지지", "무작위 수준을 이겨야 채택"],
              ], widths=[1.1, 4.0, 1.7, 4.5, 4.7], font_size=7.5)

    add_heading(doc, "40퍼센트 초과를 위한 포트폴리오 설계", 1)
    add_para(doc,
             "현재 결과에서 RMSE2 단독 29.35퍼센트와 S8 39.84퍼센트의 단순 혼합은 수익률 가중평균만으로 40퍼센트를 넘기 어렵다. 목표에 도달하려면 첫째 RMSE2 거래당 평균 순수익 1.37퍼센트를 높이거나 둘째 비어 있는 자본의 회전율을 높이거나 셋째 상관이 낮은 양의 기대수익 소매를 더하거나 넷째 위험조정 성과가 개선된 뒤 제한적 위험 예산을 늘려야 한다.", refs=(1,))
    add_para(doc,
             "수익률 확대 순서는 신호 개선 다음 자본 효율 다음 위험 조정이어야 한다. 처음부터 레버리지를 높이면 평균회귀의 핵심 꼬리위험인 계속되는 하락과 스프레드 붕괴가 복리 손실로 확대된다. 변동성 관리 연구는 고변동기에 노출을 줄이는 접근이 샤프를 높일 수 있음을 보이므로 고정 20퍼센트 슬롯과 역변동성 슬롯을 공정 비교하는 편이 낫다.", refs=(17,))
    add_table(doc,
              ["목표", "최소 문턱", "이유"],
              [
                  ["순수 OOS CAGR", "> 40%", "최종 포트폴리오 목표이며 단일 탐색 표가 아님"],
                  ["OOS MDD", "> -40% 권고", "기존 S8보다 손실 깊이를 줄여야 의미 있음"],
                  ["Calmar", "> 1.0", "수익률 확대가 낙폭 확대만으로 생긴 결과 배제"],
                  ["연도 안정성", "양의 연도 8년 이상", "소수 호황연도 집중 완화"],
                  ["집중도", "상위 한 해 로그성장의 30% 미만", "S8형 대형 연도 의존 통제"],
                  ["비용 민감도", "편도 10 25 50bp에서 순위 유지", "평균회귀와 페어의 회전율 위험"],
                  ["다중검정", "PBO와 Reality Check 통과", "최고 설정의 우연 선택 통제"],
              ], widths=[3.0, 4.2, 8.0], font_size=8.1)

    page_break(doc)
    add_heading(doc, "검증 설계", 1)
    add_para(doc,
             "전략 수가 늘어날수록 가장 높은 CAGR은 자연스럽게 올라간다. White의 Reality Check는 탐색한 최선 모델이 벤치마크보다 실제로 우월한지를 평가하고 Bailey 등의 PBO는 선택된 최상위 규칙이 표본 외에서 하위권으로 뒤집힐 확률을 추정한다. 금융 예측변수의 표본 외 수익이 평균 26퍼센트 감소하고 공표 후 58퍼센트 감소했다는 결과도 높은 과거 CAGR을 그대로 미래 기대값으로 쓰면 안 되는 이유다.", refs=(13, 14, 15))
    add_para(doc,
             "Harvey Liu Zhu는 수백 개 팩터가 탐색된 환경에서 통상적인 t값 2가 부족하고 신규 발견에는 3을 넘는 더 높은 문턱이 필요하다고 제안했다. 이 연구에서는 매개변수 조합 수를 사전에 등록하고 모든 실패 결과까지 저장해야 한다.", refs=(16,))
    add_numbered(doc, [
        "기준선 동결은 현행 RMSE2의 2배 하단 진입 다음날 시가 최대 60봉 중심선 복귀 청산 5슬롯 종목당 20퍼센트 편도 10bp 비용을 변경하지 않고 재현한다.",
        "가설 파일은 후보 전략별 경제적 이유 신호 정의 매개변수 후보와 예상 실패 상태를 실행 전에 기록한다. 같은 아이디어의 배수만 바꾼 변형도 독립 시도로 센다.",
        "시간 분리는 확장형 walk forward로 구성한다. 예를 들어 2010년부터 직전 연도까지 훈련하고 다음 한 해를 시험하며 라벨 보유기간과 겹치는 경계는 purge한다.",
        "종목 우주는 각 날짜에 실제 거래 가능했던 종목을 사용한다. 현재 구성종목만 과거로 소급하지 않고 상장폐지 티커변경 가격 오류는 자동 보정하지 않은 예외 목록으로 남긴다.",
        "체결은 신호 다음 거래일 시가를 사용하고 매수와 매도 비용 시장충격 대차비용을 분리한다. 동일 종목 중복 보유와 신호 간 슬롯 충돌 규칙도 사전 고정한다.",
        "성과는 CAGR MDD Calmar Sharpe 거래수 보유기간 회전율 평균 중앙값 승률 profit factor 연도별 수익을 모두 보고한다. 최고 CAGR만으로 채택하지 않는다.",
        "강건성은 비용 10 25 50bp 기간 절반 분할 최고 연도 제거 상위 기여 종목 제거 섹터 제거 진입 하루 지연과 매개변수 인접값을 포함한다.",
        "최종 선택은 순수 OOS 결과만 사용하며 탐색용 전체기간 성과와 명확히 분리한다. 채택되지 않은 설정도 결과 카탈로그에 보존한다.",
    ])

    add_heading(doc, "룩어헤드와 데이터 오류 통제", 1)
    add_bullets(doc, [
        "피벗 저점은 오른쪽 확인봉이 지난 뒤에만 가용하다. 차트에 보이는 과거 피벗 날짜가 신호 가용일이 아니다.",
        "회귀 계수 RMSE ATR 지지 군집 공적분 검정과 PCA는 신호일 종가까지의 데이터만 사용한다.",
        "상장폐지된 약세 종목을 빼면 평균회귀 성과가 특히 과대평가될 수 있다. 현재 프로젝트 지침처럼 누락 종목은 예외로 명시하고 성과 범위를 제한한다.",
        "수익 발표 기업행동 분할과 비정상 가격은 삭제보다 플래그를 우선한다. 필터를 만들면 훈련 구간에서만 임계값을 정한다.",
        "동일한 역사에 반복적으로 질문한 횟수를 trial ledger에 누적한다. 보고서에 나온 최종 설정만 세는 방식은 PBO를 과소평가한다.",
    ])
    add_para(doc,
             "SEC도 가상 백테스트 성과를 이해하려면 기준 가정 위험과 한계를 충분히 제시해야 한다고 강조한다. 이 문서의 40퍼센트는 투자 성과 예측이나 보장이 아니라 검증해야 할 연구 문턱이다.", refs=(19,))

    page_break(doc)
    add_heading(doc, "추천 실험 묶음", 1)
    add_table(doc,
              ["실험", "핵심 신호", "고정 후보", "청산", "예상 기여"],
              [
                  ["A", "섹터 잔차 하단 이탈", "창 60 120 배수 1.5 2 2.5", "잔차 0 또는 0.5σ", "시장 하락 오신호 감소"],
                  ["B", "업종 대비 5일 20일 잔차", "하위 5 10 20%", "5 10 20일", "후보 순위 개선"],
                  ["C", "RMSE2와 상승 저점선", "피벗 3 5 접촉 2 3", "중심선 또는 추세선 위", "구조 합류"],
                  ["D", "RMSE2와 수평 지지 재진입", "군집폭 0.5 1 ATR", "중심선 또는 다음 저항", "실패 돌파 포착"],
                  ["E", "PCA 잔차 OU", "팩터 3 5 10 창 60", "잔차 0.5σ", "상관 낮은 수익"],
                  ["F", "업종 내 공적분 페어", "형성 126 252일", "0.5σ 또는 60일", "시장중립 분산"],
                  ["G", "MAD 분위수 하단", "분위 10 15 20%", "중앙값 복귀", "급락 이상치 강건성"],
                  ["H", "변동성 예산 포트폴리오", "목표 변동성 10 15 20%", "일별 재산정", "MDD와 Calmar 개선"],
              ], widths=[1.0, 4.1, 4.2, 3.2, 3.7], font_size=7.4)
    add_para(doc,
             "첫 라운드는 A B C D G만 실행하는 것이 좋다. 모두 현행 가격 데이터와 섹터 메타데이터로 구현 가능하고 공매도와 대차비용이 필요 없다. E와 F는 잔차 또는 공적분 관계의 안정성 대차 가능성 동시 체결을 추가로 다뤄야 하므로 두 번째 라운드가 적합하다.")

    add_heading(doc, "중단 기준", 1)
    add_bullets(doc, [
        "훈련 최고 설정이 인접 매개변수보다 유독 높고 표면이 절벽 모양이면 중단한다.",
        "순수 OOS에서 거래 수가 100건 미만이거나 양의 성과가 두세 해에 몰리면 보류한다.",
        "편도 비용 25bp에서 기대수익이 0에 가까워지면 실전 후보에서 제외한다.",
        "동일 섹터 제거 또는 상위 기여 종목 제거 후 성과 순위가 뒤집히면 구조적 우위로 인정하지 않는다.",
        "40퍼센트를 넘기기 위해 포지션 크기만 키웠는데 Calmar가 개선되지 않으면 실패로 본다.",
        "롱 전용 잔차 전략이 시장 베타를 제거하지 못하면 페어 또는 ETF 헤지 전략과 별도 분류한다.",
    ])

    add_heading(doc, "의사결정", 1)
    add_para(doc,
             "즉시 연구할 조합은 섹터 잔차 RMSE2와 업종 잔차 랭킹이다. 문헌 근거가 현재 신호 구조와 직접 연결되고 룩어헤드 없이 구현 가능하며 S8의 수익 집중과 다른 수익원을 만들 가능성이 가장 높다. 그 다음으로 하위 분위 추세선과 수평 피벗 군집을 독립 알파가 아닌 합류 필터로 시험한다.")
    add_para(doc,
             "최종 포트폴리오는 RMSE2 기준선 신규 잔차 평균회귀 S8 S3를 공동자본에서 비교해야 한다. 목표는 단일 전략의 화려한 전체기간 CAGR이 아니라 비용 반영 순수 OOS CAGR 40퍼센트 초과 Calmar 1 이상 상위 연도와 종목 제거 후 순위 유지다. 이 문턱을 넘지 못하면 수익률 목표를 낮추는 것이 아니라 가설을 폐기하고 다음 독립 가설로 이동한다.")

    page_break(doc)
    add_heading(doc, "출처", 1)
    add_para(doc, "본문의 대괄호 번호는 아래 원문 또는 내부 자료를 가리킨다. 웹 출처는 제목에 연결되어 있다.", space_after=8)
    for i, (author, title_text, date, url, used) in enumerate(SOURCES, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.3)
        p.paragraph_format.first_line_indent = Cm(-0.3)
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.line_spacing = 1.1
        r = p.add_run(f"{i}. {author}. ")
        set_font(r, size=8.7, bold=True)
        if url:
            add_hyperlink(p, title_text, url)
        else:
            r = p.add_run(title_text)
            set_font(r, size=8.7)
        r = p.add_run(f". {date}. 사용 내용은 {used}.")
        set_font(r, size=8.7)

    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr = footer.add_run("연구용 자료이며 과거 백테스트는 미래 수익을 보장하지 않는다")
    set_font(fr, size=8, color="666666")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    build()
