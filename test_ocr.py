"""OCR 单元测试 — 修复前先测通"""
import os, sys

# ── 必须在任何 paddle 导入之前设置 ──
os.environ["FLAGS_use_mkldnn"] = "0"       # 禁用 oneDNN（PIR 属性转换 bug 规避）
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE" # 避免 OpenMP 冲突

print("1. 环境变量:", {k: os.environ.get(k) for k in ["FLAGS_use_mkldnn", "KMP_DUPLICATE_LIB_OK"]})

# ── 导入 ──
print("2. 导入 paddleocr...")
from paddleocr import PaddleOCR
print("   OK")

# ── 初始化（尝试多种参数组合） ──
print("3. 初始化 PaddleOCR...")
ocr = None
for i, kwargs in enumerate([
    {"lang": "ch", "use_angle_cls": True, "enable_mkldnn": False},
    {"lang": "ch", "enable_mkldnn": False},
    {"lang": "ch", "use_angle_cls": True},
    {"lang": "ch"},
]):
    try:
        ocr = PaddleOCR(**kwargs)
        print(f"   组合{i+1} OK: {kwargs}")
        break
    except TypeError as e:
        print(f"   组合{i+1} TypeError: {e}")
        continue
    except Exception as e:
        print(f"   组合{i+1} FAIL: {e}")
        continue

if ocr is None:
    print("   ❌ 所有初始化都失败了")
    sys.exit(1)

# ── 创建测试图片 ──
print("4. 创建测试图片...")
from PIL import Image, ImageDraw, ImageFont
img = Image.new("RGB", (500, 120), "white")
draw = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 36)
except:
    font = ImageFont.load_default()
draw.text((20, 30), "Hello OCR 测试文字", fill="black", font=font)
test_path = os.path.join(os.path.dirname(__file__), "ocr_test_img.png")
img.save(test_path)
print(f"   已保存: {test_path}")

# ── 识别 ──
print("5. 执行 OCR 识别...")
try:
    # 先试不带 cls
    try:
        results = ocr.ocr(test_path)
        print("   ocr(img) OK")
    except TypeError:
        results = ocr.ocr(test_path, cls=True)
        print("   ocr(img, cls=True) OK")

    if results and results[0]:
        print("   识别结果:")
        for line in results[0]:
            text, conf = line[1]
            print(f"     [{conf:.3f}] {text}")
        print("   ✅ OCR 测试通过！")
    else:
        print("   ⚠️ 未识别到文字")
except Exception as e:
    print(f"   ❌ OCR 失败: {e}")
    sys.exit(1)

print("\n✅ 全部测试通过，可以开始修代码")
