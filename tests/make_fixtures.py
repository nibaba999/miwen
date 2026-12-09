"""生成测试用样本文件夹。"""
import sys, os, subprocess, shutil
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import docx, openpyxl, pptx
try:
    import pymupdf as fitz
except ImportError:
    import fitz
base = sys.argv[1]
shutil.rmtree(base, ignore_errors=True)
for d in ["杂项", "会议/2025下半年", "报表", "空文件夹", "node_modules/x"]:
    os.makedirs(os.path.join(base, d), exist_ok=True)
FONTS = ["/System/Library/Fonts/STHeiti Medium.ttc", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
         "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]
font = next(f for f in FONTS if os.path.exists(f))
def cert(path, lines, blur=0, size=(1400, 1000)):
    im = Image.new("RGB", size, (250, 245, 230)); d = ImageDraw.Draw(im); y = 120
    for t, sz in lines:
        f = ImageFont.truetype(font, sz); w = d.textlength(t, font=f)
        d.text(((size[0] - w) / 2, y), t, fill=(30, 30, 30), font=f); y += sz + 50
    if blur: im = im.filter(ImageFilter.GaussianBlur(blur))
    im.save(path, quality=90)
J = lambda *a: os.path.join(base, *a)
cert(J("杂项", "图片 1.jpg"), [("职业资格证书", 80), ("姓名：王建国   性别：男", 44), ("身份证号：110105198203154512", 40),
     ("资格种类：注册会计师", 44), ("专业：财务会计", 44), ("发证日期：2019年7月15日", 44)])
cert(J("杂项", "图片 2.png"), [("荣誉证书", 80), ("李晓梅 同志：", 48), ("在2024-2025年度工作中表现突出，", 40),
     ("被评为公司优秀员工。", 40), ("特发此证，以资鼓励。", 40)], blur=2.2)
cert(J("杂项", "IMG_0001.jpg"), [("专业技术职务任职资格证书", 60), ("王芳", 60), ("高级工程师", 50), ("2021年12月", 44)])
cert(J("杂项", "模糊.jpg"), [("聘 书", 80), ("兹聘请 周敏 同志", 44)], blur=7)
Image.new("RGB", (1200, 900), (120, 160, 200)).save(J("杂项", "风景照.jpg"), quality=95)
tmp = J("_scan.png")
cert(tmp, [("关于年终考核安排的讲话", 60), ("张卫东 副总经理", 44), ("2025年12月1日 管理工作会议", 40),
     ("一、考核时间安排在第十九周。", 40), ("二、各部门须提前提交材料。", 40)])
doc = fitz.open(); pg = doc.new_page(width=700, height=500); pg.insert_image(pg.rect, filename=tmp)
doc.save(J("会议", "2025下半年", "扫描0032.pdf")); os.remove(tmp)
doc = fitz.open(); pg = doc.new_page()
pg.insert_text((72, 72), "行政部通知：关于2026年春季团建活动的安排", fontname="china-s", fontsize=14)
pg.insert_text((72, 100), "Course selection for the spring team-building event", fontsize=12)
doc.save(J("会议", "通知.pdf"))
d = docx.Document(); d.add_paragraph("2025年第三季度工作总结"); t = d.add_table(rows=2, cols=2)
t.cell(0,0).text="负责人"; t.cell(0,1).text="陈思远"; t.cell(1,0).text="联系电话"; t.cell(1,1).text="13912345678"
d.save(J("新建文档.docx"))
wb = openpyxl.Workbook(); ws = wb.active; ws.title="业绩"; ws.append(["工号","姓名","业绩"]); ws.append(["2023012345","赵一鸣",92])
wb.save(J("报表", "表1.xlsx"))
p = pptx.Presentation(); s = p.slides.add_slide(p.slide_layouts[1]); s.shapes.title.text = "新员工入职培训"; s.placeholders[1].text = "主讲：刘洋"
p.save(J("会议", "培训.pptx"))
open(J("花名册.csv"), "w", encoding="gbk").write("工号,姓名\n2024000111,孙小美\n")
open(J("说明.txt"), "w", encoding="utf-8").write("档案室钥匙在302办公室")
open(J("_d.txt"), "w").write("Old format document about 日程表 2024")
if sys.platform == "darwin":
    subprocess.run(["textutil", "-convert", "doc", J("_d.txt"), "-output", J("旧日程.doc")], check=True)
os.remove(J("_d.txt"))
open(J("备份.zip"), "wb").write(b"PK\x05\x06" + b"\0" * 18)
open(J("node_modules", "x", "junk.txt"), "w").write("不应被索引")
open(J("~$临时.docx"), "w").write("x")
open(J("坏文件.docx"), "wb").write(b"not a docx")
os.utime(J("报表", "表1.xlsx"), (1735689600, 1735689600))  # 2025-01-01
print("fixtures ok")
