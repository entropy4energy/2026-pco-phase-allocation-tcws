from PIL import Image, ImageEnhance, ImageFilter
import numpy as np

# ====================== 用户只需修改这里 ======================
input_path  = "pco_stoi_co.tif"          # 输入的 TIF 文件路径
output_path = "pco_stoi_co_purple.tif"        # 输出文件（可改成 .png）
# =============================================================

# 1. 读取 TIF（自动处理多页，默认取第一页）
img = Image.open(input_path)
print(f"原始图像: mode={img.mode}, size={img.size}, 页数={getattr(img, 'n_frames', 1)}")

# 如果是多页 TIF，只处理第一页（需要全部处理可再告诉我）
if getattr(img, "n_frames", 1) > 1:
    img.seek(0)

# 2. 统一转为 8-bit RGB（兼容 16-bit、灰度、RGBA 等）
arr = np.array(img)

if arr.dtype == np.uint16:          # 16-bit 图像
    # 简单线性缩放到 8-bit（也可改成 percentile 拉伸）
    arr = (arr / 256).astype(np.uint8)
elif arr.dtype == np.float32 or arr.dtype == np.float64:
    arr = (arr * 255).clip(0, 255).astype(np.uint8)

# 处理通道数
if arr.ndim == 2:                   # 灰度图
    arr = np.stack([arr, arr, arr], axis=-1)
elif arr.shape[-1] == 4:            # RGBA
    arr = arr[:, :, :3]
elif arr.shape[-1] == 1:
    arr = np.concatenate([arr, arr, arr], axis=-1)

img = Image.fromarray(arr.astype(np.uint8)).convert("RGB")
arr = np.array(img)

# 3. 通道重映射：cyan → purple（核心）
new_arr = arr.copy()
new_arr[:, :, 0] = arr[:, :, 1]     # R = 原 G
new_arr[:, :, 1] = arr[:, :, 0]     # G = 原 R（很低）
new_arr[:, :, 2] = arr[:, :, 2]     # B 保持

img = Image.fromarray(new_arr)

# 4. 增强 vividness（与之前相同，可调）
# Gamma 提亮中间调
arr = np.array(img).astype(np.float32) / 255.0
arr = np.power(arr, 0.88)           # 0.82~0.92 之间调节
img = Image.fromarray((arr * 255).clip(0, 255).astype(np.uint8))

# 对比度
img = ImageEnhance.Contrast(img).enhance(1.3)   # 1.2~1.5 之间调节

# 轻度锐化（保细节）
img = img.filter(ImageFilter.UnsharpMask(
    radius=1.0,      # 1.0~1.5
    percent=70,      # 50~100
    threshold=4      # 3~6
))

# 5. 保存（推荐保存为 TIF 保持质量，也可改成 .png）
img.save(output_path)
print(f"已保存: {output_path}")
print(f"最终尺寸: {img.size}, mode: {img.mode}")