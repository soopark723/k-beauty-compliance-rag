"""Builds the small synthetic HWPX files in data/sample/kr/ used by the tests.

    python tests/make_hwpx_fixtures.py

HWPX = a zip containing Contents/section0.xml. Tables sit inside paragraphs, cells
carry their column position in <hp:cellAddr>, and merged cells (rowSpan) simply
don't appear in the rows they cover. These fixtures copy that shape with
FICTIONAL ingredients, so they're safe to commit. When a real file breaks the
parser, add a case here that reproduces it.
"""
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "sample" / "kr"
NS = ('xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" '
      'xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section"')


def tc(col, row, text, cs=1, rs=1):
    paras = "".join(f"<hp:p><hp:run><hp:t>{t}</hp:t></hp:run></hp:p>" for t in text.split("\n")) if text \
        else "<hp:p><hp:run/></hp:p>"
    return (f'<hp:tc><hp:subList>{paras}</hp:subList><hp:cellAddr colAddr="{col}" rowAddr="{row}"/>'
            f'<hp:cellSpan colSpan="{cs}" rowSpan="{rs}"/></hp:tc>')


def table(rows):
    return "<hp:tbl>" + "".join("<hp:tr>" + "".join(r) + "</hp:tr>" for r in rows) + "</hp:tbl>"


def para(text):
    return f"<hp:p><hp:run><hp:t>{text}</hp:t></hp:run></hp:p>"


def para_with(tbl):
    return f"<hp:p><hp:run>{tbl}</hp:run></hp:p>"


def write(name, body):
    xml = f'<?xml version="1.0" encoding="UTF-8"?><hs:sec {NS}>{body}</hs:sec>'
    with zipfile.ZipFile(OUT / name, "w") as z:  # named .hwp on purpose, like law.go.kr does
        z.writestr("mimetype", "application/hwp+zip")
        z.writestr("Contents/section0.xml", xml)
    print("wrote", OUT / name)


# 별표 2, real 2026 layout: 원료명 | 사용한도 | 비고 | CAS No. | 화학물질명, headings like
# "* 보존제 성분" as paragraphs between tables, a footnote block with colon lines,
# a continuation row that only adds a CAS + chemical, and one that adds a second limit.
H2 = [tc(0, 0, "원 료 명"), tc(1, 0, "사 용 한 도"), tc(2, 0, "비 고"), tc(3, 0, "CAS No."), tc(4, 0, "화학물질명")]
annex2 = (
    para("[별표 2]") + para("사용상의 제한이 필요한 원료 (샘플: 가상의 원료)")
    + para("* 보존제 성분")
    + para_with(table([
        H2,
        [tc(0, 1, "엑삼플리움애씨드 (Examplium Acid) 및 그 염류"), tc(1, 1, "엑삼플리움애씨드로서 0.5%"),
         tc(2, 1, "영유아용 제품류에는\n사용금지"), tc(3, 1, "9100-01-0"), tc(4, 1, "엑삼플리움애씨드")],
        [tc(0, 2, ""), tc(1, 2, ""), tc(2, 2, ""), tc(3, 2, "9100-06-5"), tc(4, 2, "소듐엑삼플리움")],
        [tc(0, 3, "데모놀 (Demonol)"), tc(1, 3, "사용 후 씻어내는 제품에 1%"), tc(2, 3, ""),
         tc(3, 3, "9100-02-1"), tc(4, 3, "")],
        [tc(0, 4, ""), tc(1, 4, "기타 제품에 0.2%"), tc(2, 4, ""), tc(3, 4, ""), tc(4, 4, "")],
    ]))
    + para("※ 유의사항")
    + para("2. 염류의 예 : 소듐, 포타슘")
    + para("* 기타 성분")
    + para_with(table([
        H2,
        [tc(0, 1, "샘플렉스글라이콜 (Samplex Glycol)"), tc(1, 1, "2%"), tc(2, 1, ""),
         tc(3, 1, "9100-03-2"), tc(4, 1, "")],
    ]))
)
write("sample_annex2_hwpx.hwp", annex2)

# 별표 1, real 2026 layout: 원료명 | CAS No. | 화학물질명, group entries continued on rows
# with an empty 원료명, then a 유의사항 footnote block.
annex1 = (
    para("[별표 1]") + para("사용할 수 없는 원료 (샘플: 가상의 원료)")
    + para_with(table([
        [tc(0, 0, "원료명"), tc(1, 0, "CAS No."), tc(2, 0, "화학물질명")],
        [tc(0, 1, "픽티본 (Fictivone)"), tc(1, 1, "9100-04-3"), tc(2, 1, "")],
        [tc(0, 2, "엑삼플리움 및 그 염류"), tc(1, 2, "9100-01-0"), tc(2, 2, "엑삼플리움")],
        [tc(0, 3, ""), tc(1, 3, "9100-06-5"), tc(2, 3, "소듐엑삼플리움")],
        [tc(0, 4, "노아이디움"), tc(1, 4, ""), tc(2, 4, "")],
    ]))
    + para("※ 유의사항")
    + para("1. 이 표에 지정된 원료를 알기 쉽게 찾아볼 수 있도록")
)
write("sample_annex1_hwpx.hwp", annex1)
