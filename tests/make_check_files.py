"""生成两份自检用的 PDF：一份有文字，一份是扫描图（没有文字层，要 OCR）。编译时检查打包后的程序用。"""
import pymupdf

doc = pymupdf.open()
doc.new_page().insert_text((60, 100), "Contract amount 1280 yuan, text layer", fontsize=20)
doc.save("readcheck_text.pdf")
src = pymupdf.open()
src.new_page().insert_text((60, 100), "Invoice total 1280 yuan scanned page", fontsize=24)
pix = src[0].get_pixmap(dpi=150)
out = pymupdf.open()
page = out.new_page()
page.insert_image(page.rect, pixmap=pix)
out.save("readcheck_scan.pdf")
