import numpy as np
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

# 1. RCParams 设置 (保持不变)
plt.rcParams.update({
    "text.usetex": False,
    "font.family": "Arial",
    "font.size": 10,
    "axes.labelsize": 13,
    "axes.titlesize": 13,
    "lines.linewidth": 2.5,
    "lines.markersize": 8 # 保持箭头大小
})

# 2. 数据定义 (保持不变)
di = np.arange(-3, 4, 1)
disp_A = np.abs(di)
disp_B = np.abs(di - 1) - 1
disp_C = np.abs(di + 1) - 1
disp_D = np.abs(di - 3) - 3

# 3. 创建1行4列水平布局子图 (保持不变)
fig, axs = plt.subplots(1, 4, figsize=(16, 4.5))
plt.subplots_adjust(wspace=0.5)

# 4. 优化的绘图函数
def plot_ax(ax, x, y, color, title):
    # 绘制折线
    ax.plot(x, y, color=color, linewidth=2.5)
    
    # 原点标记
    zero_idx = np.where(x == 0)[0][0]
    ax.scatter(0, y[zero_idx], color='red', s=50, zorder=5, edgecolors='black')
    
    # --- 坐标轴优化 (保持不变) ---
    ax.spines['right'].set_visible(False)
    ax.spines['top'].set_visible(False)
    ax.spines['left'].set_position('zero')
    ax.spines['bottom'].set_position('zero')
    ax.spines['left'].set_linewidth(1.2)
    ax.spines['bottom'].set_linewidth(1.2)
    ax.plot(1, 0, ">k", transform=ax.get_yaxis_transform(), clip_on=False, markersize=8)
    ax.plot(0, 1, "^k", transform=ax.get_xaxis_transform(), clip_on=False, markersize=8)
    
    # --- 刻度与范围优化 (保持不变) ---
    ax.set_xlim(-3.5, 3.5)
    ax.set_ylim(-3.5, 3.5)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    xticks = ax.get_xticks()
    yticks = ax.get_yticks()
    ax.set_xticklabels([int(t) if t != 0 else '' for t in xticks])
    ax.set_yticklabels([int(t) if t != 0 else '' for t in yticks])
    ax.tick_params(axis='both', which='major', pad=5)

    # --- 标签和标题优化 (核心修正) ---
    
    # 6. 使用 ax.text 并修正坐标
    # 'transform=ax.transAxes' 意味着坐标是相对于整个子图区域 (0,0)到(1,1)
    
    # Disp 标签:
    # x=0.48: 位于 y 轴 (x=0.5) 的左侧
    # y=1.02: 位于图顶 (y=1.0) 的上方
    # ha='right': 右对齐, va='bottom': 底部对齐
    ax.text(0.48, 1.02, 'Disp', transform=ax.transAxes, 
            fontsize=13, ha='right', va='bottom', rotation=0)
            
    # d_i 标签:
    # x=1.02: 位于图右侧 (x=1.0) 的外侧
    # y=0.48: 位于 x 轴 (y=0.5) 的下方
    # ha='left': 左对齐, va='top': 顶部对齐
    ax.text(1.02, 0.48, '$d_i$', transform=ax.transAxes, 
            fontsize=13, ha='left', va='top', rotation=0)
            
    # 7. 标题
    # 增加 pad=25 (原为15) 确保标题和 'Disp' 标签有足够间距
    ax.set_title(title, pad=25, ha='center')


# 水平绘制四个子图
plot_ax(axs[0], di, disp_A, 'black', 'Type A: $x_i = x_{gp}$')
plot_ax(axs[1], di, disp_B, 'red', 'Type B: $x_i = x_{gp} - 1$')
plot_ax(axs[2], di, disp_C, 'blue', 'Type C: $x_i = x_{gp} + 1$')
plot_ax(axs[3], di, disp_D, 'green', 'Type D: $x_i = x_{gp} - 3$')

# 保存图像
# plt.savefig('fig3_5_horizontal_optimized_labels.png', dpi=300, bbox_inches='tight')

plt.show()