# Restretch Simple

[下载插件安装包](https://github.com/zlyang3/restretch-simple/releases/download/v0.1.0/Restretch-Simple-0.1.0.zip)

[English](../README.md)

沿一个世界轴调整模型尺寸。青色区间负责伸缩，两端只平移，沿该轴的宽度保持不变。

![窗框演示](window.gif)

## 试一次窗框拉伸

1. 安装发布页提供的插件 ZIP，或在仓库根目录运行 python build.py 自行生成。不要解压安装包。打开 Blender 偏好设置，从磁盘安装并启用 Restretch Simple。
2. 打开 [Window.blend](../Window.blend)，在物体模式选中全部五个部件。鼠标放在视口，按 F3 搜索 Restretch Simple。
3. 拖动青色平面或底部条的边界，让两侧窗框都留在伸缩区外。S 切换沿当前轴吸附到顶点位置。
4. 按一次 P 切换到中心固定。按 N 输入 180cm，回车预览。两侧窗框仍各宽 10 cm。
5. 再回车应用，或 Esc 取消。预览中 Ctrl Z 撤销上一步。

金色端点用于调整总长，默认固定另一端。P 循环切换最小端、中心、最大端。无单位数字按 Blender 单位处理。切换 XYZ 会重置预览，需要连续调整时先应用。

## 适用范围

基础版支持单区、多物体和自动切面。正式版另有多区权重、刚性部件、多轴联合调整、尺寸母版、开口适配和圆弧调整。

适合独立静态网格，不支持父子层级、约束和形态键。应用后共享网格会独立，切面可能改变拓扑，请检查 UV 和修改器。缩短时会限制最小长度，避免伸缩区塌陷。
