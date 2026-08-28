from PIL import Image, ImageEnhance, ImageFilter
import numpy as np

# ====================== 用户只需修改这里 ======================
input_path  = "PCO_stoi_Mg.tif"          # 输入的蓝紫色 TIF 文件
output_path = "PCO_stoi_Mg_yellow.tif"        # 输出文件（可改成 .png）
# =============================================================

# 1. 读取 TIF
img = Image.open(input_path)
print(f"原始图像: mode={img.mode}, size={img.size}, 页数={getattr(img, 'n_frames', 1)}")

if getattr(img, "n_frames", 1) > 1:
    img.seek(0)

# 2. 统一转为 8-bit RGB
arr = np.array(img)

if arr.dtype == np.uint16:
    arr = (arr / 256).astype(np.uint8)
elif arr.dtype in (np.float32, np.float64):
    arr = (arr * 255).clip(0, 255).astype(np.uint8)

if arr.ndim == 2:                       # 灰度
    arr = np.stack([arr, arr, arr], axis=-1)
elif arr.shape[-1] == 4:                # RGBA
    arr = arr[:, :, :3]
elif arr.shape[-1] == 1:
    arr = np.concatenate([arr]*3, axis=-1)

img = Image.fromarray(arr.astype(np.uint8)).convert("RGB")
arr = np.array(img)

# ========== 颜色转换部分（蓝紫色 → 黄绿色）==========
# 核心：提取信号强度，映射为黄绿色（G 高，R 中等，B=0）
intensity = np.maximum(np.maximum(arr[:, :, 0], arr[:, :, 1]), arr[:, :, 2])

new_arr = np.zeros_like(arr)
new_arr[:, :, 0] = (intensity * 0.72).astype(np.uint8)  # R = 强度 × 0.72（控制黄色成分）
new_arr[:, :, 1] = intensity                             # G = 强度（绿色主导）
new_arr[:, :, 2] = 0                                     # B = 0
# =================================================

img = Image.fromarray(new_arr)

# 4. 增强 vividness（与之前相同，可调）
arr = np.array(img).astype(np.float32) / 255.0
arr = np.power(arr, 0.88)           # 0.82~0.92 调节亮度
img = Image.fromarray((arr * 255).clip(0, 255).astype(np.uint8))

img = ImageEnhance.Contrast(img).enhance(1.3)   # 1.2~1.5 调节对比度

img = img.filter(ImageFilter.UnsharpMask(
    radius=1.0,
    percent=70,
    threshold=4
))

# 5. 保存
img.save(output_path)
print(f"已保存: {output_path}")
print(f"最终尺寸: {img.size}, mode: {img.mode}")